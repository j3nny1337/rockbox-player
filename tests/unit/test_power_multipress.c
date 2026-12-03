/* Host tests for the Y2 power button's double/triple press
 * (firmware/target/hosted/android/power-multipress.h). */
#include <stdio.h>
#include "power-multipress.h"

static int fails, checks;
#define CHECK(c, what) do { checks++; if (!(c)) { fails++; printf("FAIL %s\n", what); } } while (0)

/* taps: press at t, release at t + 80; returns the action, polling until idle */
static enum pmp_action taps(struct pmp_state *s, const int *at, int n, int hold)
{
    enum pmp_action got = PMP_NONE;
    for (int i = 0; i < n; i++)
    {
        enum pmp_action a = pmp_press(s, at[i]);
        if (a != PMP_NONE) got = a;
        pmp_release(s, at[i] + hold);
    }
    long long now = at[n - 1] + hold;
    for (int k = 0; k < 200 && got == PMP_NONE; k++)
    {
        int t = pmp_timeout(s, now);
        if (t < 0) break;
        now += t > 0 ? t : 1;
        enum pmp_action a = pmp_poll(s, now);
        if (a != PMP_NONE) got = a;
    }
    return got;
}

int main(void)
{
    struct pmp_state s;
    pmp_reset(&s);
    CHECK(taps(&s, (int[]){0}, 1, 80) == PMP_NONE, "one press does nothing");
    CHECK(taps(&s, (int[]){1000, 1250}, 2, 80) == PMP_PLAYPAUSE, "two quick presses: play/pause");
    CHECK(taps(&s, (int[]){3000, 3250, 3500}, 3, 80) == PMP_NEXT, "three quick presses: next");
    CHECK(taps(&s, (int[]){5000, 5250, 5500, 5750}, 4, 80) == PMP_NONE, "four presses: nothing");
    CHECK(taps(&s, (int[]){7000, 7700}, 2, 80) == PMP_NONE, "two slow presses: nothing");
    CHECK(taps(&s, (int[]){9000, 9250}, 2, 900) == PMP_NONE, "a held press spoils it (power menu)");
    /* the gap is from the release: 80 ms taps 560 ms apart are 480 ms apart */
    CHECK(taps(&s, (int[]){11000, 11560}, 2, 80) == PMP_PLAYPAUSE, "gap counted from the release");
    /* a finished double press, then a new single one: the double still counts */
    pmp_reset(&s);
    pmp_press(&s, 13000); pmp_release(&s, 13080);
    pmp_press(&s, 13250); pmp_release(&s, 13330);
    CHECK(pmp_press(&s, 14500) == PMP_PLAYPAUSE, "a late press ends the earlier sequence");
    pmp_release(&s, 14580);
    CHECK(pmp_poll(&s, 15200) == PMP_NONE, "and starts a new one of its own");
    CHECK(pmp_timeout(&s, 15300) == -1, "idle afterwards");
    printf("%d/%d checks passed\n", checks - fails, checks);
    return fails != 0;
}
