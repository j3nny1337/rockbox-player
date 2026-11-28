#ifndef SHIM_STRING_EXTRA_H
#define SHIM_STRING_EXTRA_H
#include <string.h>
#include <strings.h>
static inline char *strmemccpy(char *dst, const char *src, size_t n)
{
    if (!n) return NULL;
    size_t l = strnlen(src, n - 1);
    memcpy(dst, src, l);
    dst[l] = '\0';
    return dst + l + 1;
}
#endif
