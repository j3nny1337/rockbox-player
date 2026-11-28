#ifndef SHIM_RBUNICODE_H
#define SHIM_RBUNICODE_H
/* shim: decodes Latin-1 (any codepage) to UTF-8 */
unsigned char *iso_decode_ex(const unsigned char *iso, unsigned char *utf8,
                             int cp, int count, int utf8_size);
#endif
