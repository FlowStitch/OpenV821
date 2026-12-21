/* Integrates the real still-frame encoder with a synthetic NV12 capture. */
#define main camera_capture_main
#include "../src/video/v821-mjpeg-auto2.c"
#undef main
#include <assert.h>

static void encode_and_check(const uint8_t *frame, enum v821_orientation mode)
{
    unsigned char *jpg;
    unsigned long size;
    assert(encode_jpeg(frame, mode, &jpg, &size) == 0);
    struct jpeg_decompress_struct d;
    struct jpeg_error_mgr error;
    d.err = jpeg_std_error(&error);
    jpeg_create_decompress(&d);
    jpeg_mem_src(&d, jpg, size);
    assert(jpeg_read_header(&d, TRUE) == JPEG_HEADER_OK);
    d.out_color_space = JCS_YCbCr;
    jpeg_start_decompress(&d);
    assert(d.output_width == 640 && d.output_height == 360 && d.output_components == 3);
    const uint8_t y_values[] = {45, 85, 145, 210};
    const uint8_t u_values[] = {65, 135, 90, 175};
    const uint8_t v_values[] = {180, 90, 150, 130};
    uint8_t buffer[640 * 3];
    JSAMPROW row = buffer;
    while (d.output_scanline < d.output_height) {
        unsigned y = d.output_scanline;
        assert(jpeg_read_scanlines(&d, &row, 1) == 1);
        if (y != 20 && y != 339)
            continue;
        unsigned band = (y >= 180) ^ !!(mode & V821_VERTICAL);
        for (unsigned column = 0; column < 2; column++) {
            unsigned x = column ? 619 : 20;
            unsigned index = band * 2 + (column ^ !!(mode & V821_HORIZONTAL));
            assert(abs(buffer[x * 3] - y_values[index]) <= 4);
            assert(abs(buffer[x * 3 + 1] - u_values[index]) <= 4);
            assert(abs(buffer[x * 3 + 2] - v_values[index]) <= 4);
        }
    }
    jpeg_finish_decompress(&d);
    jpeg_destroy_decompress(&d);
    free(jpg);
}

int main(void)
{
    assert(v821_oriented_row(1, 5, 12, V821_VERTICAL) == 36);
    assert(v821_oriented_column(0, 4, V821_HORIZONTAL) == 3);
    assert(v821_orientation_parse("rotate180") == V821_ROTATE_180);
    assert(v821_orientation_parse("unsupported") == V821_NORMAL);
    const uint8_t y_values[] = {45, 85, 145, 210};
    const uint8_t u_values[] = {65, 135, 90, 175};
    const uint8_t v_values[] = {180, 90, 150, 130};
    static uint8_t frame[640 * (368 + 180)];
    for (unsigned y = 0; y < 360; y++)
        for (unsigned x = 0; x < 640; x++)
            frame[y * 640 + x] = y_values[2 * (y >= 180) + (x >= 320)];
    for (unsigned y = 0; y < 180; y++)
        for (unsigned x = 0; x < 640; x += 2) {
            unsigned index = 2 * (y >= 90) + (x >= 320);
            frame[640 * 368 + y * 640 + x] = u_values[index];
            frame[640 * 368 + y * 640 + x + 1] = v_values[index];
        }
    unsetenv("QUERY_STRING");
    encode_and_check(frame, V821_NORMAL);
    encode_and_check(frame, V821_VERTICAL);
    encode_and_check(frame, V821_HORIZONTAL);
    encode_and_check(frame, V821_ROTATE_180);
    encode_and_check(frame, V821_NORMAL);
    return 0;
}
