#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/videodev2.h>

#define MAXBUF 8

static void *mem[MAXBUF][VIDEO_MAX_PLANES];
static size_t sizes[MAXBUF][VIDEO_MAX_PLANES];

static int xioctl(int fd, unsigned long cmd, void *arg)
{
    int r;
    do {
        r = ioctl(fd, cmd, arg);
    } while (r < 0 && errno == EINTR);
    return r;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);

    const char *device = argc > 1 ? argv[1] : "/dev/video4";
    const char *output = "/tmp/frame.nv12";
    int fd = -1, result = 1;
    int streaming = 0;
    unsigned int count = 0, np = 0;
    enum v4l2_buf_type type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;

    printf("V821 Independent Capture Test\n");
    printf("Device: %s\n", device);

    fd = open(device, O_RDWR | O_NONBLOCK);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    int input = 0;
    if (xioctl(fd, VIDIOC_S_INPUT, &input) < 0)
        perror("VIDIOC_S_INPUT");
    else
        printf("Input 0 selected\n");

    struct v4l2_format fmt = {0};
    fmt.type = type;
    fmt.fmt.pix_mp.width = 640;
    fmt.fmt.pix_mp.height = 360;
    fmt.fmt.pix_mp.pixelformat = V4L2_PIX_FMT_NV12;
    fmt.fmt.pix_mp.field = V4L2_FIELD_NONE;

    if (xioctl(fd, VIDIOC_S_FMT, &fmt) < 0) {
        perror("VIDIOC_S_FMT");
        goto cleanup;
    }

    printf("S_FMT returned planes=%u\n", fmt.fmt.pix_mp.num_planes);
    if (xioctl(fd, VIDIOC_G_FMT, &fmt) < 0) { perror("VIDIOC_G_FMT"); goto cleanup; }
    printf("G_FMT returned planes=%u\n", fmt.fmt.pix_mp.num_planes);
    np = fmt.fmt.pix_mp.num_planes;

    struct v4l2_streamparm sp = {0};
    sp.type = fmt.type;

    sp.parm.capture.timeperframe.numerator = 1;
    sp.parm.capture.timeperframe.denominator = 30;

    if (xioctl(fd, VIDIOC_S_PARM, &sp) < 0)
        perror("VIDIOC_S_PARM");
    else
        printf("Requested 30 FPS\n");

    memset(&sp, 0, sizeof(sp));
    sp.type = fmt.type;

    if (xioctl(fd, VIDIOC_G_PARM, &sp) < 0)
        perror("VIDIOC_G_PARM");
    else
        printf("Actual frame interval: %u/%u seconds\n",
            sp.parm.capture.timeperframe.numerator,
            sp.parm.capture.timeperframe.denominator);

    uint32_t fourcc = fmt.fmt.pix_mp.pixelformat;

    printf("Negotiated: %ux%u %c%c%c%c, planes=%u\n",
        fmt.fmt.pix_mp.width, fmt.fmt.pix_mp.height,
        fourcc & 255, (fourcc >> 8) & 255,
        (fourcc >> 16) & 255, (fourcc >> 24) & 255, np);

    if (!np || np > VIDEO_MAX_PLANES || fourcc != V4L2_PIX_FMT_NV12) {
        printf("Unexpected capture format\n");
        goto cleanup;
    }

    for (unsigned p = 0; p < np; p++)
        printf("Plane %u: size=%u stride=%u\n", p,
            fmt.fmt.pix_mp.plane_fmt[p].sizeimage,
            fmt.fmt.pix_mp.plane_fmt[p].bytesperline);

    struct v4l2_requestbuffers req = {0};
    req.count = 2;
    req.type = type;
    req.memory = V4L2_MEMORY_MMAP;

    if (xioctl(fd, VIDIOC_REQBUFS, &req) < 0) {
        perror("VIDIOC_REQBUFS");
        goto cleanup;
    }

    printf("Allocated buffers: %u\n", req.count);

    if (!req.count || req.count > MAXBUF)
        goto cleanup;

    count = req.count;

    for (unsigned i = 0; i < count; i++) {
        struct v4l2_buffer buf = {0};
        struct v4l2_plane planes[VIDEO_MAX_PLANES] = {0};

        buf.type = type;
        buf.memory = V4L2_MEMORY_MMAP;
        buf.index = i;
        buf.length = np;
        buf.m.planes = planes;

        if (xioctl(fd, VIDIOC_QUERYBUF, &buf) < 0) {
            perror("VIDIOC_QUERYBUF");
            goto cleanup;
        }

        for (unsigned p = 0; p < np; p++) {
            sizes[i][p] = planes[p].length;
            mem[i][p] = mmap(NULL, planes[p].length,
                PROT_READ | PROT_WRITE, MAP_SHARED,
                fd, planes[p].m.mem_offset);

            if (mem[i][p] == MAP_FAILED) {
                perror("mmap");
                goto cleanup;
            }
        }

        if (xioctl(fd, VIDIOC_QBUF, &buf) < 0) {
            perror("VIDIOC_QBUF");
            goto cleanup;
        }
    }

    printf("Starting stream...\n");

    if (xioctl(fd, VIDIOC_STREAMON, &type) < 0) {
        perror("VIDIOC_STREAMON");
        goto cleanup;
    }

    streaming = 1;
    printf("Waiting for frame...\n");

    struct pollfd pfd = {fd, POLLIN, 0};
    int pr = poll(&pfd, 1, 5000);

    if (pr <= 0) {
        printf("Frame timeout or poll error: %d\n", pr);
        goto cleanup;
    }

    struct v4l2_buffer buf = {0};
    struct v4l2_plane planes[VIDEO_MAX_PLANES] = {0};
    buf.type = type;
    buf.memory = V4L2_MEMORY_MMAP;
    buf.length = np;
    buf.m.planes = planes;

    if (xioctl(fd, VIDIOC_DQBUF, &buf) < 0) {
        perror("VIDIOC_DQBUF");
        goto cleanup;
    }

    if (buf.index >= count || (buf.flags & V4L2_BUF_FLAG_ERROR)) {
        printf("Invalid or damaged frame\n");
        goto cleanup;
    }

    FILE *f = fopen(output, "wb");
    if (!f) {
        perror("fopen");
        goto cleanup;
    }

    size_t total = 0;
    for (unsigned p = 0; p < np; p++) {
        size_t used = planes[p].bytesused;
        size_t offset = planes[p].data_offset;

        if (used <= offset || used > sizes[buf.index][p]) {
            printf("Invalid or empty plane %u\n", p);
            fclose(f);
            unlink(output);
            goto cleanup;
        }

        size_t n = used - offset;
        if (fwrite((char *)mem[buf.index][p] + offset, 1, n, f) != n) {
            perror("fwrite");
            fclose(f);
            unlink(output);
            goto cleanup;
        }
        total += n;
    }

    if (fclose(f) != 0) {
        perror("fclose");
        unlink(output);
        goto cleanup;
    }

    printf("CAPTURE SUCCESS: %zu bytes saved to %s\n", total, output);
    result = 0;

cleanup:
    if (streaming)
        xioctl(fd, VIDIOC_STREAMOFF, &type);

    for (unsigned i = 0; i < count; i++)
        for (unsigned p = 0; p < np; p++)
            if (mem[i][p] && mem[i][p] != MAP_FAILED)
                munmap(mem[i][p], sizes[i][p]);

    close(fd);
    return result;
}
