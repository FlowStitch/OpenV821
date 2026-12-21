#ifndef V821_ORIENTATION_H
#define V821_ORIENTATION_H

#include <stddef.h>
#include <string.h>

enum v821_orientation {
    V821_NORMAL = 0, V821_HORIZONTAL = 1, V821_VERTICAL = 2, V821_ROTATE_180 = 3
};

static inline enum v821_orientation v821_orientation_parse(const char *value)
{
    if (!strcmp(value, "horizontal")) return V821_HORIZONTAL;
    if (!strcmp(value, "vertical")) return V821_VERTICAL;
    if (!strcmp(value, "rotate180")) return V821_ROTATE_180;
    return V821_NORMAL;
}

static inline size_t v821_oriented_index(size_t position, size_t extent, unsigned flip)
{
    return flip ? extent - 1 - position : position;
}

/* The horizontal index counts pixels for Y and UV pairs for interleaved chroma. */
static inline size_t v821_oriented_row(size_t row, size_t rows, size_t stride,
                                      enum v821_orientation direction)
{
    return v821_oriented_index(row, rows, direction & V821_VERTICAL) * stride;
}

static inline size_t v821_oriented_column(size_t column, size_t columns,
                                         enum v821_orientation direction)
{
    return v821_oriented_index(column, columns, direction & V821_HORIZONTAL);
}

#endif
