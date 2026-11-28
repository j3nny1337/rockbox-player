#ifndef SHIM_FONT_H
#define SHIM_FONT_H
/* shim: every character is `font` pixels wide, so tests choose the width */
int font_getstringsize(const unsigned char *str, int *w, int *h, int font);
#endif
