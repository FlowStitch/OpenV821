#define _GNU_SOURCE
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <poll.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>

#define STAT_CONFIG  0xC00856DFUL
#define STAT_REQUEST 0xC01056E0UL
#define STAT_ENABLE  0xC00456E1UL
#define STAT_EVENT   0x08000101
#define CAPACITY     131072
#define PIXELS       14400
#define SET_EXP_GAIN 0xC02056FDUL
#define EXP_MIN      64
#define EXP_MAX      12912
#define GAIN_MIN     16
#define GAIN_MAX     239

static int set_exp_gain(int fd, int exp, int gain)
{
    uint32_t data[8] = {0};
    data[0] = exp;
    data[3] = gain;
    return ioctl(fd, SET_EXP_GAIN, data);
}

static unsigned char buf[CAPACITY];
static volatile sig_atomic_t stop;

struct stat_request {
    uint32_t ptr, size, word2, flags;
};

static void interrupted(int sig)
{
    (void)sig;
    stop = 1;
}

_Static_assert(sizeof(void *) == 4, "RV32 required");
_Static_assert(sizeof(struct stat_request) == 16, "ABI mismatch");

int main(void)
{
    int rc = 1;
    int enabled = 0;
    int changed = 0;
    int fatal = 0;
    int samples = 0;
    setvbuf(stdout, NULL, _IONBF, 0);
    signal(SIGINT, interrupted);
    signal(SIGTERM, interrupted);

    puts("V821 Independent Automatic Exposure and Gain");

    int sensor = open("/dev/v4l-subdev0", O_RDWR);
    int stats = open("/dev/v4l-subdev7", O_RDWR | O_NONBLOCK);

    if (sensor < 0 || stats < 0) {
        perror("open");
        return 1;
    }

    struct v4l2_control c = {
        .id = V4L2_CID_EXPOSURE
    };

    if (ioctl(sensor, VIDIOC_G_CTRL, &c) < 0) {
        perror("Get exposure");
        return 1;
    }

    int original = c.value;
    int exposure = original > EXP_MAX ? EXP_MAX : original;
    exposure &= ~15;

    c.id = V4L2_CID_GAIN;
    if (ioctl(sensor, VIDIOC_G_CTRL, &c) < 0) {
        perror("Get gain");
        return 1;
    }

    int original_gain = c.value;
    int gain = original_gain;

    if (gain < GAIN_MIN || gain > GAIN_MAX) {
        puts("Unexpected gain; aborting");
        return 1;
    }

    printf("Original gain: %d\\n", gain);

    if (original < EXP_MIN || original > 1048576) {
        puts("Unexpected exposure; aborting");
        return 1;
    }

    printf("Original exposure: %d\n", original);

    uint32_t cfg[2] = {0x6a00, 0};
    uint32_t enable = 1;

    struct v4l2_event_subscription sub = {0};
    sub.type = STAT_EVENT;

    if (ioctl(stats, STAT_CONFIG, cfg) < 0 ||
        ioctl(stats, VIDIOC_SUBSCRIBE_EVENT, &sub) < 0 ||
        ioctl(stats, STAT_ENABLE, &enable) < 0) {
        perror("Statistics initialization");
        goto cleanup;
    }

    enabled = 1;

    struct pollfd pfd = {
        .fd = stats,
        .events = POLLPRI
    };

    for (int n = 0; n < 600 && !stop; n++) {
        if (poll(&pfd, 1, 500) <= 0)
            continue;

        struct v4l2_event ev = {0};
        if (ioctl(stats, VIDIOC_DQEVENT, &ev) < 0 ||
            ev.type != STAT_EVENT || ev.u.data[6])
            continue;

        memset(buf, 0xa5, sizeof(buf));

        struct stat_request req = {
            .ptr = (uint32_t)(uintptr_t)buf,
            .size = sizeof(buf)
        };

        if (ioctl(stats, STAT_REQUEST, &req) < 0) {
            if (errno != EBUSY && errno != EAGAIN) {
                perror("STAT_REQUEST");
                fatal = 1;
                break;
            }
            usleep(100000);
            continue;
        }

        size_t end = 0;
        for (size_t i = 0; i < sizeof(buf); i++)
            if (buf[i] != 0xa5)
                end = i + 1;

        size_t offset;
        if (end >= 0xd530 && end <= 0xd540)
            offset = 0x9d00;
        else if (end >= 0x6b30 && end <= 0x6b40)
            offset = 0x3300;
        else {
            printf("Unknown statistics layout: %zu\n", end);
            continue;
        }

        unsigned sum = 0;
        for (size_t i = 0; i < PIXELS; i++)
            sum += buf[offset + i];

        int mean = sum / PIXELS;
        int next_exp = exposure;
        int next_gain = gain;

        samples++;

        int factor = 10000 / (mean > 0 ? mean : 1);
        if (factor < 55) factor = 55;
        if (factor > 160) factor = 160;

        if (mean > 110) {
            if (gain > GAIN_MIN)
                next_gain = gain * factor / 100;
            else
                next_exp = (exposure * factor / 100) & ~15;
        }
        else if (mean < 90) {
            if (exposure < EXP_MAX)
                next_exp = ((exposure * factor / 100) + 15) & ~15;
            else
                next_gain = (gain * factor + 99) / 100;
        }

        if (next_exp < EXP_MIN) next_exp = EXP_MIN;
        if (next_exp > EXP_MAX) next_exp = EXP_MAX;
        if (next_gain < GAIN_MIN) next_gain = GAIN_MIN;
        if (next_gain > GAIN_MAX) next_gain = GAIN_MAX;

        if ((!changed && original != exposure) ||
            next_exp != exposure || next_gain != gain) {

            changed = 1;

            if (set_exp_gain(sensor, next_exp, next_gain) < 0) {
                perror("Set exposure/gain");
                fatal = 1;
                break;
            }

            exposure = next_exp;
            gain = next_gain;
        }

        printf("Luminance=%3d Target=100 Exposure=%5d Gain=%3d%s\\n",
               mean, exposure, gain,
               exposure == EXP_MAX && gain == GAIN_MAX
                   ? " MAX" : "");

        usleep(100000);
    }
    rc = fatal || samples == 0 ? 1 : 0;

cleanup:
    if (enabled) {
        enable = 0;
        if (ioctl(stats, STAT_ENABLE, &enable) < 0)
            perror("Disable statistics");
    }

    if (changed) {
        if (set_exp_gain(sensor, original, original_gain) < 0) {
            perror("Restore exposure/gain");
            rc = 1;
        } else {
            printf("Restored exposure=%d gain=%d\\n",
                   original, original_gain);
        }
    }

    close(stats);
    close(sensor);
    return rc;
}
