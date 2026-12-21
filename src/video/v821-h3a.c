#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>

#define STAT_CONFIG 0xC00856DFUL
#define STAT_REQUEST 0xC01056E0UL
#define STAT_ENABLE 0xC00456E1UL
#define STAT_EVENT 0x08000101
#define CAPACITY 131072

struct stat_request {
    uint32_t ptr;
    uint32_t size;
    uint32_t word2;
    uint32_t flags;
};

_Static_assert(sizeof(void *) == 4, "RV32 required");
_Static_assert(sizeof(struct stat_request) == 16, "ABI mismatch");

static unsigned char buf[CAPACITY];

int main(void)
{
    int fd, rc = 1;
    uint32_t cfg[2] = {0x6a00, 0};
    uint32_t enable = 1;
    size_t changed = 0, nonzero = 0, end = 0;

    setvbuf(stdout, NULL, _IONBF, 0);
    puts("V821 Independent H3A Probe");

    fd = open("/dev/v4l-subdev7", O_RDWR | O_NONBLOCK);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    puts("Configuring statistics...");
    if (ioctl(fd, STAT_CONFIG, cfg) < 0) {
        perror("STAT_CONFIG");
        goto done;
    }

    printf("Config: size=%u mode=%u\n", cfg[0], cfg[1]);

    struct v4l2_event_subscription sub = {0};
    sub.type = STAT_EVENT;

    if (ioctl(fd, VIDIOC_SUBSCRIBE_EVENT, &sub) < 0) {
        perror("SUBSCRIBE_EVENT");
        goto done;
    }

    puts("Enabling statistics...");
    if (ioctl(fd, STAT_ENABLE, &enable) < 0) {
        perror("STAT_ENABLE");
        goto done;
    }

    struct pollfd pfd = {
        .fd = fd,
        .events = POLLPRI
    };


    struct stat_request req = {0};
    int success = 0;

    for (int n = 0; n < 30; n++) {
        int ready = poll(&pfd, 1, 1000);
        if (ready <= 0) {
            puts("Event timeout");
            break;
        }

        struct v4l2_event ev = {0};
        if (ioctl(fd, VIDIOC_DQEVENT, &ev) < 0)
            continue;

        printf("Event %d: type=0x%08x sequence=%u error=%u\n",
               n + 1, ev.type, ev.sequence, ev.u.data[6]);

        if (ev.u.data[6])
            continue;

        memset(buf, 0xa5, sizeof(buf));

        req.ptr = (uint32_t)(uintptr_t)buf;
        req.size = sizeof(buf);
        req.word2 = 0;
        req.flags = 0;

        if (ioctl(fd, STAT_REQUEST, &req) == 0) {
            success = 1;
            break;
        }

        int err = errno;
        printf("Request: %s\n", strerror(err));

        if (err != EBUSY && err != EAGAIN)
            break;
    }

    if (!success) {
        puts("No valid statistics buffer received");
        goto disable;
    }

    for (size_t i = 0; i < sizeof(buf); i++) {
        if (buf[i] != 0xa5) {
            changed++;
            end = i + 1;
            if (buf[i] != 0)
                nonzero++;
        }
    }

    printf("Returned size: %u\n", req.size);
    printf("Word2: %u\n", req.word2);
    printf("Changed bytes: %zu\n", changed);
    printf("Nonzero changed bytes: %zu\n", nonzero);
    printf("Last changed offset: %zu\n", end);

    FILE *f = fopen("/tmp/v821-h3a.bin", "wb");
    if (f) {
        if (fwrite(buf, 1, sizeof(buf), f) == sizeof(buf))
            rc = 0;
        fclose(f);
    }

disable:
    enable = 0;
    puts("Disabling statistics...");
    if (ioctl(fd, STAT_ENABLE, &enable) < 0)
        perror("STAT_DISABLE");

done:
    close(fd);
    return rc;
}
