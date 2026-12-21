#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/videodev2.h>
#include <poll.h>
#include <time.h>

#define CHECK(x) do { if ((x) < 0) { perror(#x); exit(1); } } while (0)

int main(void)
{
    int fd = open("/dev/video4", O_RDWR);
    CHECK(fd);

    int input = 0;
    CHECK(ioctl(fd, VIDIOC_S_INPUT, &input));

    struct v4l2_format f = {0};
    f.type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    f.fmt.pix_mp.width = 1280;
    f.fmt.pix_mp.height = 720;
    f.fmt.pix_mp.pixelformat = V4L2_PIX_FMT_NV12;
    f.fmt.pix_mp.field = V4L2_FIELD_NONE;

    CHECK(ioctl(fd, VIDIOC_S_FMT, &f));
    CHECK(ioctl(fd, VIDIOC_G_FMT, &f));
    printf("Negotiated resolution: %ux%u\n", f.fmt.pix_mp.width, f.fmt.pix_mp.height);

    if (f.fmt.pix_mp.num_planes != 1) {
        fprintf(stderr, "Unexpected plane count\n");
        return 1;
    }

    struct v4l2_streamparm sp = {0};
    sp.type = f.type;
    sp.parm.capture.timeperframe.numerator = 1;
    sp.parm.capture.timeperframe.denominator = 30;
    CHECK(ioctl(fd, VIDIOC_S_PARM, &sp));
    CHECK(ioctl(fd, VIDIOC_G_PARM, &sp));

    printf("Driver interval: %u/%u\n",
        sp.parm.capture.timeperframe.numerator,
        sp.parm.capture.timeperframe.denominator);

    struct v4l2_requestbuffers req = {0};
    req.count = 3;
    req.type = f.type;
    req.memory = V4L2_MEMORY_MMAP;
    CHECK(ioctl(fd, VIDIOC_REQBUFS, &req));

    for (unsigned i = 0; i < req.count; i++) {
        struct v4l2_buffer b = {0};
        struct v4l2_plane p[1] = {0};

        b.type = f.type;
        b.memory = req.memory;
        b.index = i;
        b.length = 1;
        b.m.planes = p;

        CHECK(ioctl(fd, VIDIOC_QUERYBUF, &b));

        void *m = mmap(NULL, p[0].length,
            PROT_READ | PROT_WRITE, MAP_SHARED,
            fd, p[0].m.mem_offset);

        if (m == MAP_FAILED) {
            perror("mmap");
            return 1;
        }

        CHECK(ioctl(fd, VIDIOC_QBUF, &b));
    }

    enum v4l2_buf_type type = f.type;
    CHECK(ioctl(fd, VIDIOC_STREAMON, &type));

    struct timespec start, end;
    unsigned errors = 0;
    struct pollfd pollfd = {fd, POLLIN, 0};

    puts("Starting 300-frame interval benchmark...");
    fflush(stdout);

    for (int i = 0; i <= 310; i++) {
        struct v4l2_buffer b = {0};
        struct v4l2_plane p[1] = {0};

        b.type = type;
        b.memory = req.memory;
        b.length = 1;
        b.m.planes = p;

        if (poll(&pollfd, 1, 3000) <= 0) {
            puts("Capture timeout");
            return 1;
        }

        CHECK(ioctl(fd, VIDIOC_DQBUF, &b));

        if (i >= 10 && (b.flags & V4L2_BUF_FLAG_ERROR))
            errors++;

        if (i == 10)
            clock_gettime(CLOCK_MONOTONIC, &start);

        if (i == 310)
            clock_gettime(CLOCK_MONOTONIC, &end);

        CHECK(ioctl(fd, VIDIOC_QBUF, &b));
    }

    CHECK(ioctl(fd, VIDIOC_STREAMOFF, &type));

    double elapsed = end.tv_sec - start.tv_sec
        + (end.tv_nsec - start.tv_nsec) / 1e9;

    printf("Frame intervals: 300\n");
    printf("Elapsed: %.3f seconds\n", elapsed);
    printf("Measured FPS: %.3f\n", 300.0 / elapsed);
    printf("Buffer errors: %u\n", errors);

    close(fd);
    return 0;
}
