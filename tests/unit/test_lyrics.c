/* Host unit tests for apps/gui/skin_engine/skin_lyrics.c (synced lyrics,
 * translations, wrapping and text fitting).  Built and run by
 * tests/unit/run.sh against each Rockbox tree's copy of the file. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
#include "metadata.h"
#include "skin_lyrics.h"

/* ---------------------------------------------------------------- shims */
struct test_settings { int default_codepage; } global_settings;
static int full_updates;
void skin_request_full_update(int skin) { (void)skin; full_updates++; }

int font_getstringsize(const unsigned char *s, int *w, int *h, int font)
{
    int n = 0;
    for (; *s; s++)
        if ((*s & 0xC0) != 0x80)
            n++;                    /* count UTF-8 characters */
    if (w) *w = n * font;
    if (h) *h = font;
    return 0;
}

unsigned char *iso_decode_ex(const unsigned char *iso, unsigned char *utf8,
                             int cp, int count, int utf8_size)
{
    (void)cp;
    unsigned char *end = utf8 + utf8_size;
    while (count-- > 0 && utf8 < end)
    {
        unsigned c = *iso++;
        if (c < 0x80)
            *utf8++ = c;
        else
        {
            if (utf8 + 2 > end) break;
            *utf8++ = 0xC0 | (c >> 6);
            *utf8++ = 0x80 | (c & 0x3F);
        }
    }
    return utf8;
}

/* same behaviour as Rockbox's read_line(): strips \r, stops at \n or when full */
int read_line(int fd, char *buffer, int buffer_size)
{
    if (!buffer || buffer_size-- <= 0) { errno = EINVAL; return -1; }
    int count = 0, num_read = 0;
    char c;
    while (count < buffer_size)
    {
        ssize_t r = read(fd, &c, 1);
        if (r <= 0) break;
        num_read++;
        if (c == '\n') break;
        if (c == '\r') continue;
        buffer[count++] = c;
    }
    buffer[count] = '\0';
    return num_read;
}

/* ---------------------------------------------------------------- harness */
static int failures, checks;
static const char *current;
#define CHECK(cond) do { checks++; if (!(cond)) { failures++; \
    printf("  FAIL %s:%d [%s] %s\n", __FILE__, __LINE__, current, #cond); } } while (0)
#define CHECK_STR(got, want) do { const char *_g = (got), *_w = (want); checks++; \
    if ((_g == NULL) != (_w == NULL) || (_g && strcmp(_g, _w))) { failures++; \
    printf("  FAIL %s:%d [%s] got \"%s\" want \"%s\"\n", __FILE__, __LINE__, \
           current, _g ? _g : "(null)", _w ? _w : "(null)"); } } while (0)

static char dir[] = "/tmp/rbp-lyrics-XXXXXX";
static int track_no;
static struct mp3entry id3;

/* writes <dir>/tN.lrc (unless lrc is NULL) and points id3 at <dir>/tN.flac */
static void track(const char *lrc)
{
    char path[MAX_PATH];
    track_no++;
    if (lrc)
    {
        snprintf(path, sizeof(path), "%s/t%d.lrc", dir, track_no);
        FILE *f = fopen(path, "wb");
        fputs(lrc, f);
        fclose(f);
    }
    snprintf(id3.path, sizeof(id3.path), "%s/t%d.flac", dir, track_no);
}

static const char *line(unsigned long ms, int rel)
{ return skin_lyrics_get_line(&id3, ms, rel, false); }
static const char *tr(unsigned long ms, int rel)
{ return skin_lyrics_get_line(&id3, ms, rel, true); }

/* ---------------------------------------------------------------- tests */
static void test_basic(void)
{
    current = "basic";
    track("[ar:Someone]\n[ti:Song]\n[00:01.00]One\n[00:03.50]Two\n[00:07.00]Three\n");
    CHECK(skin_lyrics_available(&id3));
    CHECK(!skin_lyrics_has_translations(&id3));
    CHECK_STR(line(0, 0), NULL);            /* before the first line */
    CHECK_STR(line(0, 1), "One");           /* ...but the next one is known */
    CHECK_STR(line(1000, 0), "One");
    CHECK_STR(line(3499, 0), "One");
    CHECK_STR(line(3500, 0), "Two");
    CHECK_STR(line(3500, -1), "One");
    CHECK_STR(line(3500, 1), "Three");
    CHECK_STR(line(99999, 0), "Three");
    CHECK_STR(line(99999, 1), NULL);
}

static void test_time_formats(void)
{
    current = "time formats";
    track("[00:01]A\n[00:02.5]B\n[00:03.25]C\n[00:04.125]D\n[00:05:50]E\n[1:06.00]F\n");
    CHECK_STR(line(1000, 0), "A");
    CHECK_STR(line(2499, 0), "A");
    CHECK_STR(line(2500, 0), "B");
    CHECK_STR(line(3250, 0), "C");
    CHECK_STR(line(4125, 0), "D");
    CHECK_STR(line(5500, 0), "E");
    CHECK_STR(line(66000, 0), "F");
}

static void test_multi_stamps_and_sorting(void)
{
    current = "repeated stamps, unsorted file";
    track("[00:10.00]Verse 2\n[00:02.00][00:12.00]Chorus\n[00:01.00]Verse 1\n");
    CHECK_STR(line(1000, 0), "Verse 1");
    CHECK_STR(line(2000, 0), "Chorus");
    CHECK_STR(line(10000, 0), "Verse 2");
    CHECK_STR(line(12000, 0), "Chorus");
}

static void test_offset(void)
{
    current = "offset";
    track("[offset:+500]\n[00:02.00]Early\n");
    CHECK_STR(line(1499, 0), NULL);
    CHECK_STR(line(1500, 0), "Early");
    track("[offset:-1000]\n[00:02.00]Late\n");
    CHECK_STR(line(2999, 0), NULL);
    CHECK_STR(line(3000, 0), "Late");
}

static void test_translations(void)
{
    current = "translations";
    track("[tr:en]\n[00:01.00]사랑해\n[00:01.00]I love you\n"
          "[00:04.00]English line\n[00:06.00]고마워\n[00:06.00]Thank you\n");
    CHECK(skin_lyrics_has_translations(&id3));
    CHECK_STR(line(1000, 0), "사랑해");
    CHECK_STR(tr(1000, 0), "I love you");
    CHECK_STR(line(4000, 0), "English line");
    CHECK_STR(tr(4000, 0), NULL);           /* untranslated line */
    CHECK_STR(line(4000, 1), "고마워");      /* translation isn't its own line */
    CHECK_STR(tr(4000, 1), "Thank you");
    CHECK_STR(tr(4000, -1), "I love you");

    current = "same stamps without [tr:]";
    track("[00:00.00]Title\n[00:00.00]Artist\n[00:02.00]First\n");
    CHECK(!skin_lyrics_has_translations(&id3));
    CHECK_STR(line(2000, -1), "Artist");    /* stable order kept */
    CHECK_STR(line(2000, -2), "Title");

    current = "translation of a multi-stamp line";
    track("[tr:en]\n[00:01.00][00:05.00]Hola\n[00:01.00][00:05.00]Hello\n");
    CHECK_STR(tr(1000, 0), "Hello");
    CHECK_STR(tr(5000, 0), "Hello");

    current = "empty translation line isn't paired";
    track("[tr:en]\n[00:01.00]Hola\n[00:01.00]\n[00:03.00]Adios\n");
    CHECK_STR(tr(1000, 0), NULL);
}

static void test_unsynced_and_missing(void)
{
    current = "unsynced (all stamps equal)";
    track("[00:00.00]Line one\n[00:00.00]Line two\n");
    CHECK(!skin_lyrics_available(&id3));
    CHECK_STR(line(5000, 0), NULL);

    current = "no .lrc file";
    track(NULL);
    CHECK(!skin_lyrics_available(&id3));

    current = "no time stamps at all";
    track("just some text\nno stamps here\n");
    CHECK(!skin_lyrics_available(&id3));

    current = "no id3";
    CHECK(!skin_lyrics_available(NULL));
    CHECK_STR(skin_lyrics_get_line(NULL, 0, 0, false), NULL);
}

static void test_encodings_and_cleanup(void)
{
    current = "UTF-8 BOM";
    track("\xef\xbb\xbf[00:01.00]Bom line\n");
    CHECK_STR(line(1000, 0), "Bom line");

    current = "Latin-1 line decoded";
    track("[00:01.00]caf\xe9\n[00:02.00]na\xefve\n");
    CHECK_STR(line(1000, 0), "caf\xc3\xa9");
    CHECK_STR(line(2000, 0), "na\xc3\xafve");

    current = "CRLF and whitespace trimmed";
    track("[00:01.00]  spaced  \r\n[00:02.00]\tnext\r\n");
    CHECK_STR(line(1000, 0), "spaced");
    CHECK_STR(line(2000, 0), "next");

    current = "enhanced LRC word stamps removed";
    track("[00:01.00]<00:01.00>Hello <00:01.50>world\n");
    CHECK_STR(line(1000, 0), "Hello world");

    current = "angle brackets that aren't stamps kept";
    track("[00:01.00]<3 you\n");
    CHECK_STR(line(1000, 0), "<3 you");

    current = "blank lyric line is a gap";
    track("[00:01.00]Sing\n[00:03.00]\n[00:05.00]Again\n");
    CHECK_STR(line(3000, 0), NULL);
    CHECK_STR(line(3000, 1), "Again");
}

static void test_limits(void)
{
    current = "more lines than fit";
    char *big = malloc(700 * 24);
    big[0] = '\0';
    for (int i = 0; i < 700; i++)
    {
        char l[32];
        snprintf(l, sizeof(l), "[%02d:%02d.00]L%d\n", i / 60, i % 60, i);
        strcat(big, l);
    }
    track(big);
    free(big);
    CHECK(skin_lyrics_available(&id3));
    CHECK_STR(line(0, 0), "L0");
    CHECK_STR(line(511000, 0), "L511");     /* 512 lines kept */
    CHECK_STR(line(600000, 0), "L511");

    current = "very long source line";
    char longl[2000] = "[00:01.00]";
    memset(longl + 10, 'x', 1500);
    strcpy(longl + 1510, "\n[00:02.00]after\n");
    track(longl);
    CHECK_STR(line(2000, 0), "after");      /* no crash, next line still read */
}

static void test_reload_on_track_change(void)
{
    current = "track change reloads";
    track("[00:01.00]First song\n");
    CHECK_STR(line(1000, 0), "First song");
    track("[00:01.00]Second song\n");
    CHECK_STR(line(1000, 0), "Second song");
}

static void test_wrapping(void)
{
    char buf[256];
    current = "fits on one row";
    track("[00:01.00]short line\n");
    /* 10 chars * 10px = 100px */
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 0, 100, 10, buf, sizeof(buf)), "short line");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 1, 100, 10, buf, sizeof(buf)), NULL);

    current = "balanced two-row wrap";
    track("[00:01.00]aaaa bbbb cccc dddd\n");    /* 19 chars */
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 0, 150, 10, buf, sizeof(buf)), "aaaa bbbb");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 1, 150, 10, buf, sizeof(buf)), "cccc dddd");

    current = "second row too long gets ...";
    track("[00:01.00]aaaa bbbbbbbbbbbbbbbbbbbb\n");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 0, 100, 10, buf, sizeof(buf)), "aaaa");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 1, 100, 10, buf, sizeof(buf)), "bbbbbbb...");

    current = "no spaces (CJK): break at last fitting character";
    track("[00:01.00]가나다라마바사아\n");          /* 8 chars */
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 0, 50, 10, buf, sizeof(buf)), "가나다라마");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 1, 50, 10, buf, sizeof(buf)), "바사아");

    current = "single row with ellipsis";
    track("[00:01.00]abcdefghijkl\n");
    CHECK_STR(skin_lyrics_get_single(&id3, 1000, 0, false, 80, 10, buf, sizeof(buf)), "abcde...");
    CHECK_STR(skin_lyrics_get_single(&id3, 1000, 0, false, 200, 10, buf, sizeof(buf)), "abcdefghijkl");

    current = "translation wraps independently";
    track("[tr:en]\n[00:01.00]짧다\n[00:01.00]it is short and that is fine\n");
    /* 28 chars in 15-char rows: balanced 15 + 12 */
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, true, 0, 150, 10, buf, sizeof(buf)), "it is short and");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, true, 1, 150, 10, buf, sizeof(buf)), "that is fine");
    CHECK_STR(skin_lyrics_get_wrapped(&id3, 1000, 0, false, 0, 150, 10, buf, sizeof(buf)), "짧다");
}

static void test_text_helpers(void)
{
    char buf[64];
    current = "skin_text_ellipsize";
    CHECK_STR(skin_text_ellipsize("Artist", 100, 10, buf, sizeof(buf)), "Artist");
    CHECK_STR(skin_text_ellipsize("A Very Long Artist Name", 100, 10, buf, sizeof(buf)), "A Very...");
    CHECK_STR(skin_text_ellipsize("Tiny", 20, 10, buf, sizeof(buf)), "...");

    current = "skin_text_fits";
    CHECK(skin_text_fits("abcd", 40, 10));
    CHECK(!skin_text_fits("abcde", 40, 10));

    current = "skin_text_row";
    CHECK_STR(skin_text_row("one two three", 0, 80, 10, buf, sizeof(buf)), "one two");
    CHECK_STR(skin_text_row("one two three", 1, 80, 10, buf, sizeof(buf)), "three");
    CHECK_STR(skin_text_row("short", 1, 80, 10, buf, sizeof(buf)), NULL);
    CHECK_STR(skin_text_row("short", 0, 80, 10, buf, sizeof(buf)), "short");

    current = "small buffers are safe";
    char tiny[4];
    CHECK(skin_text_ellipsize("abcdefgh", 30, 10, tiny, sizeof(tiny)) != NULL);
    CHECK(strlen(skin_text_row("abcdefgh ijk", 0, 80, 10, tiny, sizeof(tiny))) < sizeof(tiny));
}

static void test_toggle(void)
{
    current = "lyrics view toggle";
    bool before = skin_lyrics_view;
    int updates = full_updates;
    skin_lyrics_toggle_view();
    CHECK(skin_lyrics_view == !before);
    CHECK(full_updates == updates + 1);
    skin_lyrics_toggle_view();
    CHECK(skin_lyrics_view == before);
}

int main(void)
{
    if (!mkdtemp(dir)) { perror("mkdtemp"); return 2; }
    test_basic();
    test_time_formats();
    test_multi_stamps_and_sorting();
    test_offset();
    test_translations();
    test_unsynced_and_missing();
    test_encodings_and_cleanup();
    test_limits();
    test_reload_on_track_change();
    test_wrapping();
    test_text_helpers();
    test_toggle();
    char cmd[300];
    snprintf(cmd, sizeof(cmd), "rm -rf %s", dir);
    system(cmd);
    printf("%d checks, %d failed\n", checks, failures);
    return failures ? 1 : 0;
}
