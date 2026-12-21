#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>

#define SET_EXP_GAIN 0xC02056FDUL

static volatile sig_atomic_t stop;

static void interrupted(int sig)
{
    stop = 1;
}

static int get(int fd, unsigned id)
{
    struct v4l2_control c = { .id = id };
    if (ioctl(fd, VIDIOC_G_CTRL, &c) < 0)
        return -1;
    return c.value;
}

static int set(int fd, int exposure, int gain)
{
    uint32_t data[8] = {0};
    data[0] = exposure;
    data[3] = gain;
    return ioctl(fd, SET_EXP_GAIN, data);
}

int main(void)
{
    int fd = open("/dev/v4l-subdev0", O_RDWR);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    int exp = get(fd, V4L2_CID_EXPOSURE);
    int gain = get(fd, V4L2_CID_GAIN);

    if (exp < 64 || gain < 16 || gain > 239) {
        fprintf(stderr, "Unexpected sensor state\n");
        close(fd);
        return 1;
    }

    signal(SIGINT, interrupted);
    signal(SIGTERM, interrupted);

    printf("Original exposure: %d\n", exp);
    printf("Original gain: %d\n", gain);

    int effective = exp > 12912 ? 12912 : exp;
    int testgain = gain / 2;
    if (testgain < 16) testgain = 16;

    printf("Testing exposure=%d gain=%d\n",
           effective, testgain);

    if (set(fd, effective, testgain) < 0) {
        perror("SET_EXP_GAIN");
        close(fd);
        return 1;
    }

    printf("Readback exposure: %d\n",
           get(fd, V4L2_CID_EXPOSURE));
    printf("Readback gain: %d\n",
           get(fd, V4L2_CID_GAIN));

    printf("Watch the video for 8 seconds...\n");
    fflush(stdout);

    for (int i = 0; i < 8 && !stop; i++)
        sleep(1);

    int rc = set(fd, exp, gain);
    if (rc < 0)
        perror("Restore");
    else
        printf("Restored exposure=%d gain=%d\n", exp, gain);

    close(fd);
    return rc < 0;
}
