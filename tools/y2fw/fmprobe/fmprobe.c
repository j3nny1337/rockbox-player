/* fmprobe: try the Y2's FM receiver from adb (root), the way radio-android.c
 * drives it, and print what the chip reports.
 *   fmprobe scan            power up, RSSI for every 100 kHz 87.5-108.0
 *   fmprobe tune <MHz>...   RSSI / mono-stereo for each, both antennas,
 *                           and with forced mono
 * Build: tools/y2fw/fmprobe/build.sh   Run: adb push + adb shell */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define FM_IOC(nr) (0xC004F500u | (nr))
struct fm_tune_parm { uint8_t err, band, space, hilo; uint16_t freq; };

static int fd;
static int io(unsigned nr, void *arg, const char *what)
{
    int r = ioctl(fd, FM_IOC(nr), arg);
    if (r < 0) fprintf(stderr, "%s (nr %u): %s\n", what, nr, strerror(errno));
    return r;
}
static int tune(int f100k, unsigned nr)
{
    struct fm_tune_parm p = { 0, 1, 1, 0, (uint16_t)f100k };
    int r = io(nr, &p, nr ? "tune" : "powerup");
    return r < 0 ? r : p.err;
}
static int rssi(void) { int32_t v = -999; io(7, &v, "getrssi"); return v; }
static int monostereo(void) { int32_t v = -1; io(13, &v, "getmonostereo"); return v; }

int main(int argc, char **argv)
{
    if (argc < 2) { fprintf(stderr, "usage: fmprobe scan | tune MHz...\n"); return 2; }
    fd = open("/dev/fm", O_RDWR);
    if (fd < 0) { perror("open /dev/fm"); return 1; }
    if (tune(1000, 0) < 0) return 1;                     /* power up at 100.0 */
    int32_t chip = 0; io(10, &chip, "chipid");
    int32_t ana = 0; io(30, &ana, "antenna long");
    printf("powered up, chip %#x\n", (unsigned)(chip & 0xffff));
    if (!strcmp(argv[1], "scan")) {
        for (int f = 875; f <= 1080; f++) {
            tune(f, 2); usleep(60000);
            printf("%d.%d %d %d\n", f / 10, f % 10, rssi(), monostereo());
        }
    } else {
        for (int i = 2; i < argc; i++) {
            int f = (int)(atof(argv[i]) * 10 + 0.5);
            for (int a = 0; a <= 1; a++) {
                int32_t v = a; io(30, &v, "antenna");
                tune(f, 2); usleep(400000);
                printf("%s antenna=%d rssi=%d monostereo=%d\n", argv[i], a, rssi(), monostereo());
            }
            int32_t v = 0; io(30, &v, "antenna");
            int32_t m = 1; io(37, &m, "set mono"); tune(f, 2); usleep(400000);
            printf("%s forced-mono(1) rssi=%d monostereo=%d\n", argv[i], rssi(), monostereo());
            m = 0; io(37, &m, "set stereo"); tune(f, 2); usleep(400000);
            printf("%s stereo(0)      rssi=%d monostereo=%d\n", argv[i], rssi(), monostereo());
        }
    }
    int32_t t = 0; io(1, &t, "powerdown");
    close(fd);
    return 0;
}
