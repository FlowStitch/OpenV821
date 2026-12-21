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
#include <jpeglib.h>
#include <signal.h>
#include <time.h>
#include <sys/file.h>

#include "v821-orientation.h"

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


static uint64_t milliseconds(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}


#define AE_IOCTL 0xC02056FDUL

struct ae_state {
    int fd, started, disabled, changed;
    int exp, gain, original_exp, original_gain;
    uint64_t next;
};

static int ae_get(int fd, unsigned id)
{
    struct v4l2_control c = { .id = id };
    if (ioctl(fd, VIDIOC_G_CTRL, &c) < 0)
        return -1;
    return c.value;
}

static int ae_set(int fd, int exp, int gain)
{
    uint32_t data[8] = {0};
    data[0] = exp;
    data[3] = gain;
    return ioctl(fd, AE_IOCTL, data);
}

static void ae_update(struct ae_state *a,
                      const uint8_t *frame, uint64_t now)
{
    if (a->disabled)
        return;

    if (!a->started) {
        a->started = 1;
        a->fd = open("/dev/v4l-subdev0", O_RDWR);

        if (a->fd < 0) {
            a->disabled = 1;
            return;
        }

        a->original_exp = ae_get(a->fd, V4L2_CID_EXPOSURE);
        a->original_gain = ae_get(a->fd, V4L2_CID_GAIN);

        if (a->original_exp < 64 ||
            a->original_exp > 1048576 ||
            a->original_gain < 16 ||
            a->original_gain > 239) {
            a->disabled = 1;
            return;
        }

        a->exp = a->original_exp > 12912 ?
                 12912 : a->original_exp;
        a->exp &= ~15;
        a->gain = a->original_gain;
        a->next = now + 200;

        fprintf(stderr, "Integrated AEGC enabled\n");
        return;
    }

    if (now < a->next)
        return;

    a->next = now + 100;

    unsigned sum = 0;

    for (unsigned y = 0; y < 360; y += 4)
        for (unsigned x = 0; x < 640; x += 4)
            sum += frame[y * 640 + x];

    int mean = sum / 14400;
    int exp = a->exp;
    int gain = a->gain;

    int factor = 10000 / (mean > 0 ? mean : 1);
    if (factor < 55) factor = 55;
    if (factor > 160) factor = 160;

    if (mean > 110) {
        if (gain > 16)
            gain = gain * factor / 100;
        else
            exp = (exp * factor / 100) & ~15;
    } else if (mean < 90) {
        if (exp < 12912)
            exp = ((exp * factor / 100) + 15) & ~15;
        else
            gain = (gain * factor + 99) / 100;
    }

    if (exp < 64) exp = 64;
    if (exp > 12912) exp = 12912;
    if (gain < 16) gain = 16;
    if (gain > 239) gain = 239;

    if ((!a->changed && a->original_exp != a->exp) ||
        exp != a->exp || gain != a->gain) {

        a->changed = 1;

        if (ae_set(a->fd, exp, gain) < 0) {
            perror("AEGC update");
            a->disabled = 1;
            return;
        }

        a->exp = exp;
        a->gain = gain;
    }
}

static void ae_close(struct ae_state *a)
{
    if (a->fd >= 0) {
        if (a->changed &&
            ae_set(a->fd, a->original_exp,
                   a->original_gain) < 0)
            perror("AEGC restore");

        close(a->fd);
    }
}



static int awb_cb_q8, awb_cr_q8, awb_y = 160;

static void awb_update(const uint8_t *frame, uint64_t now)
{
    static uint64_t next;
    static int initialized;

    const char *query = getenv("QUERY_STRING");

    if ((query && strstr(query, "awb=off")) || now < next)
        return;

    next = now + 250;

    unsigned hist[256] = {0};

    for (unsigned y = 0; y < 360; y += 4)
        for (unsigned x = 0; x < 640; x += 4)
            hist[frame[y * 640 + x]]++;

    unsigned total = 0;
    int threshold = 255;

    for (int i = 0; i < 256; i++) {
        total += hist[i];
        if (total >= 10800) {
            threshold = i;
            break;
        }
    }

    if (threshold < 80) threshold = 80;
    if (threshold > 225) threshold = 225;

    const uint8_t *uv = frame + 640 * 368;
    int swap = query && strstr(query, "uv=swap");

    int sum_cb = 0, sum_cr = 0, sum_y = 0, count = 0;

    for (unsigned y = 0; y < 360; y += 4) {
        for (unsigned x = 0; x < 640; x += 4) {
            int yy = frame[y * 640 + x];

            if (yy < threshold || yy > 240)
                continue;

            const uint8_t *p = uv + (y / 2) * 640 + x;

            int cb = p[swap] - 128;
            int cr = p[1 - swap] - 128;

            if (abs(cb) > 45 || abs(cr) > 45)
                continue;

            sum_cb += cb;
            sum_y += yy;
            sum_cr += cr;
            count++;
        }
    }

    if (count < 100)
        return;

    awb_y = sum_y / count;
    int target_cb = -sum_cb * 256 / count;
    int target_cr = -sum_cr * 256 / count;

    if (target_cb < -40 * 256) target_cb = -40 * 256;
    if (target_cb >  40 * 256) target_cb =  40 * 256;
    if (target_cr < -40 * 256) target_cr = -40 * 256;
    if (target_cr >  40 * 256) target_cr =  40 * 256;

    if (!initialized) {
        awb_cb_q8 = target_cb;
        awb_cr_q8 = target_cr;
        initialized = 1;
    } else {
        awb_cb_q8 += (target_cb - awb_cb_q8) / 4;
        awb_cr_q8 += (target_cr - awb_cr_q8) / 4;
    }
}


static enum v821_orientation read_orientation(void)
{
    FILE *file = fopen("/media/FastIoT_factoryTest/image-orientation", "r");
    if (!file)
        return V821_NORMAL;
    char line[64];
    int valid = fgets(line, sizeof(line), file) && fgetc(file) == EOF;
    fclose(file);
    if (!valid)
        return V821_NORMAL;
    line[strcspn(line, "\n")] = '\0';
    char *flags = strchr(line, ',');
    if (!flags || strlen(flags) != 4 || flags[2] != ','
        || (flags[1] != '0' && flags[1] != '1') || (flags[3] != '0' && flags[3] != '1'))
        return V821_NORMAL;
    *flags = '\0';
    return v821_orientation_parse(line);
}

static int encode_jpeg(const uint8_t *nv12, enum v821_orientation orientation,
                       unsigned char **out,
                       unsigned long *outlen)
{
    struct jpeg_compress_struct c;
    struct jpeg_error_mgr err;

    c.err = jpeg_std_error(&err);
    jpeg_create_compress(&c);

    *out = NULL;
    *outlen = 0;
    jpeg_mem_dest(&c, out, outlen);

    c.image_width = 640;
    c.image_height = 360;
    c.input_components = 3;
    c.in_color_space = JCS_YCbCr;

    jpeg_set_defaults(&c);
    jpeg_set_quality(&c, 65, TRUE);
    c.raw_data_in = TRUE;
    c.dct_method = JDCT_IFAST;

    jpeg_start_compress(&c, TRUE);

    const uint8_t *uv = nv12 + 640 * 368;
    const char *query = getenv("QUERY_STRING");
    int swap = query && strstr(query, "uv=swap");
    int expand = query && strstr(query, "range=expand");
    int cb = 0, cr = 0;

    if (query && strstr(query, "cb="))
        cb = atoi(strstr(query, "cb=") + 3);
    if (query && strstr(query, "cr="))
        cr = atoi(strstr(query, "cr=") + 3);

    if (cb < -40) cb = -40;
    if (cb >  40) cb =  40;
    if (cr < -40) cr = -40;
    if (cr >  40) cr =  40;

    int auto_cb = awb_cb_q8 * (expand ? 255 : 224) / (256 * 224);
    int auto_cr = awb_cr_q8 * (expand ? 255 : 224) / (256 * 224);

    if (cb < -60) cb = -60;
    if (cb >  60) cb =  60;
    if (cr < -60) cr = -60;
    if (cr >  60) cr =  60;


    uint8_t yl[256], ul[256], vl[256];

    for (int i = 0; i < 256; i++) {
        int yy = expand ? (i-16)*255/219 : i;
        int cc = expand ? (i-128)*255/224+128 : i;
        int uu = cc + cb;
        int vv = cc + cr;

        yl[i] = yy < 0 ? 0 : yy > 255 ? 255 : yy;
        ul[i] = uu < 0 ? 0 : uu > 255 ? 255 : uu;
        vl[i] = vv < 0 ? 0 : vv > 255 ? 255 : vv;
    }


    uint8_t u[8][320], v[8][320], ybuf[16][640];
    JSAMPROW yr[16], ur[8], vr[8];
    JSAMPARRAY planes[3] = {yr, ur, vr};

    while (c.next_scanline < c.image_height) {
        unsigned base = c.next_scanline;

        for (unsigned i = 0; i < 16; i++) {
            unsigned y = base + i;
            if (y >= 360) y = 359;

            const uint8_t *row = nv12 + v821_oriented_row(y, 360, 640, orientation);
            for (unsigned x = 0; x < 640; x++)
                ybuf[i][x] = yl[row[v821_oriented_column(x, 640, orientation)]];
            yr[i] = ybuf[i];

        }

        for (unsigned i = 0; i < 8; i++) {
            unsigned y = base / 2 + i;
            if (y >= 180) y = 179;

            size_t source_y = v821_oriented_row(y, 180, 640, orientation);
            const uint8_t *row = uv + source_y;
            const uint8_t *luma = nv12 + source_y * 2;

            for (unsigned x = 0; x < 320; x++) {
                size_t source_x = v821_oriented_column(x, 320, orientation) * 2;
                int yy = luma[source_x];
                int strength = (yy - 16) * 192 /
                               (awb_y > 16 ? awb_y - 16 : 1);

                if (strength < 0) strength = 0;
                if (strength > 192) strength = 192;

                int uu = ul[row[source_x + swap]] +
                         auto_cb * strength / 256;
                int vv = vl[row[source_x + 1 - swap]] +
                         auto_cr * strength / 256;

                u[i][x] = uu < 0 ? 0 : uu > 255 ? 255 : uu;
                v[i][x] = vv < 0 ? 0 : vv > 255 ? 255 : vv;
            }

            ur[i] = u[i];
            vr[i] = v[i];
        }

        jpeg_write_raw_data(&c, planes, 16);
    }

    jpeg_finish_compress(&c);
    jpeg_destroy_compress(&c);
    return 0;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);

    const char *device = "/dev/video4";
    const char *output = "/tmp/frame.nv12";
    int fd = -1, result = 1;
    int streaming = 0;
    struct ae_state ae = { .fd = -1 };
    enum v821_orientation orientation = read_orientation();

    const char *ae_query = getenv("QUERY_STRING");
    if (ae_query && strstr(ae_query, "ae=off"))
        ae.disabled = 1;
    unsigned int count = 0, np = 0;
    enum v4l2_buf_type type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;

    fprintf(stderr, "V821 Independent Capture Test\n");
    fprintf(stderr, "Device: %s\n", device);

    signal(SIGPIPE, SIG_IGN);

    int lockfd = open("/tmp/v821-mjpeg.lock", O_CREAT | O_RDWR, 0600);
    if (lockfd < 0 || flock(lockfd, LOCK_EX | LOCK_NB) < 0) {
        printf("Status: 503 Service Unavailable\r\n"
               "Content-Type: text/plain\r\n\r\n"
               "Camera stream already in use\n");
        return 1;
    }

    fd = open(device, O_RDWR | O_NONBLOCK);
    if (fd < 0) {
        perror("open");
        return 1;
    }

    int input = 0;
    if (xioctl(fd, VIDIOC_S_INPUT, &input) < 0)
        perror("VIDIOC_S_INPUT");
    else
        fprintf(stderr, "Input 0 selected\n");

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

    fprintf(stderr, "S_FMT returned planes=%u\n", fmt.fmt.pix_mp.num_planes);
    if (xioctl(fd, VIDIOC_G_FMT, &fmt) < 0) { perror("VIDIOC_G_FMT"); goto cleanup; }
    fprintf(stderr, "G_FMT returned planes=%u\n", fmt.fmt.pix_mp.num_planes);
    np = fmt.fmt.pix_mp.num_planes;

    struct v4l2_streamparm sp = {0};
    sp.type = fmt.type;

    sp.parm.capture.timeperframe.numerator = 1;
    sp.parm.capture.timeperframe.denominator = 30;

    if (xioctl(fd, VIDIOC_S_PARM, &sp) < 0)
        perror("VIDIOC_S_PARM");
    else
        fprintf(stderr, "Requested 30 FPS\n");

    memset(&sp, 0, sizeof(sp));
    sp.type = fmt.type;

    if (xioctl(fd, VIDIOC_G_PARM, &sp) < 0)
        perror("VIDIOC_G_PARM");
    else
        fprintf(stderr, "Actual frame interval: %u/%u seconds\n",
            sp.parm.capture.timeperframe.numerator,
            sp.parm.capture.timeperframe.denominator);

    uint32_t fourcc = fmt.fmt.pix_mp.pixelformat;

    fprintf(stderr, "Negotiated: %ux%u %c%c%c%c, planes=%u\n",
        fmt.fmt.pix_mp.width, fmt.fmt.pix_mp.height,
        fourcc & 255, (fourcc >> 8) & 255,
        (fourcc >> 16) & 255, (fourcc >> 24) & 255, np);

    if (np != 1 || fmt.fmt.pix_mp.width != 640 ||
        fmt.fmt.pix_mp.height != 360 || fourcc != V4L2_PIX_FMT_NV12 ||
        (fmt.fmt.pix_mp.plane_fmt[0].bytesperline != 0 &&
         fmt.fmt.pix_mp.plane_fmt[0].bytesperline != 640)) {
        fprintf(stderr, "Unexpected capture format\n");
        goto cleanup;
    }

    for (unsigned p = 0; p < np; p++)
        fprintf(stderr, "Plane %u: size=%u stride=%u\n", p,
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

    fprintf(stderr, "Allocated buffers: %u\n", req.count);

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

    fprintf(stderr, "Starting stream...\n");

    if (xioctl(fd, VIDIOC_STREAMON, &type) < 0) {
        perror("VIDIOC_STREAMON");
        goto cleanup;
    }

    streaming = 1;
    fprintf(stderr, "Waiting for frame...\n");


    printf("Content-Type: multipart/x-mixed-replace; boundary=v821frame\r\n"
           "Cache-Control: no-store\r\n\r\n");

    uint64_t next_frame = 0;

    while (1) {
        struct pollfd pfd = {fd, POLLIN, 0};
        int pr = poll(&pfd, 1, 5000);

        if (pr <= 0)
            break;

        struct v4l2_buffer buf = {0};
        struct v4l2_plane planes[VIDEO_MAX_PLANES] = {0};

        buf.type = type;
        buf.memory = V4L2_MEMORY_MMAP;
        buf.length = np;
        buf.m.planes = planes;

        if (xioctl(fd, VIDIOC_DQBUF, &buf) < 0) {
            if (errno == EAGAIN) continue;
            break;
        }

        if (buf.index >= count)
            break;

        unsigned char *jpeg = NULL;
        unsigned long jpeg_size = 0;
        uint64_t now = milliseconds();

        size_t used = planes[0].bytesused;
        size_t offset = planes[0].data_offset;

        if (!(buf.flags & V4L2_BUF_FLAG_ERROR) &&
            used <= sizes[buf.index][0] &&
            used >= offset &&
            used - offset >= 353280) {

            const uint8_t *frame =
                (const uint8_t *)mem[buf.index][0] + offset;

            ae_update(&ae, frame, now);
            awb_update(frame, now);

            if (now >= next_frame) {
                encode_jpeg(frame, orientation, &jpeg, &jpeg_size);
                next_frame = now + 100;
            }
        }

        if (xioctl(fd, VIDIOC_QBUF, &buf) < 0) {
            free(jpeg);
            break;
        }

        if (jpeg) {
            int ok =
                printf("--v821frame\r\nContent-Type: image/jpeg\r\n"
                       "Content-Length: %lu\r\n\r\n", jpeg_size) >= 0;

            if (ok)
                ok = fwrite(jpeg, 1, jpeg_size, stdout) == jpeg_size;

            if (ok)
                ok = printf("\r\n") >= 0 && fflush(stdout) == 0;

            free(jpeg);

            if (!ok)
                break;
        }
    }

    result = 0;

cleanup:
    ae_close(&ae);
    if (streaming)
        xioctl(fd, VIDIOC_STREAMOFF, &type);

    for (unsigned i = 0; i < count; i++)
        for (unsigned p = 0; p < np; p++)
            if (mem[i][p] && mem[i][p] != MAP_FAILED)
                munmap(mem[i][p], sizes[i][p]);

    close(fd);
    return result;
}
