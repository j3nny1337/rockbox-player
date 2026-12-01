/* Host test for the Y2's whole-step volume buttons (volume-steps.h), against
 * a copy of RockboxPCM.java's set_volume()/postVolume() arithmetic. */
#include <math.h>
#include <stdio.h>
#include "volume-steps.h"

static int fails, checks;
#define CHECK(c, ...) do { checks++; if (!(c)) { fails++; printf("FAIL " __VA_ARGS__); printf("\n"); } } while (0)

/* RockboxPCM.set_volume(): the stream step a Rockbox volume plays at */
static int java_step(int vol, int n)
{
    float fraction = 1 - (vol * 10 / -990.0f);
    return (int)ceilf(n * fraction);
}
/* RockboxPCM.postVolume(): the Rockbox volume for Android's step s */
static int java_post(int s, int n) { return ((n - s) * -99) / n; }

int main(void)
{
    int ns[] = { 5, 7, 8, 15, 16, 25, 30, 49 };
    for (unsigned i = 0; i < sizeof ns / sizeof *ns; i++)
    {
        int n = ns[i];
        for (int s = 0; s <= n; s++)
        {
            int canon = (99 * s) / n - 99;
            CHECK(java_step(canon, n) == s, "n=%d s=%d: canonical volume %d plays at step %d", n, s, canon, java_step(canon, n));
            /* after Android moved to s with the screen off, a press moves on from s */
            int v = java_post(s, n);
            int want_up = s < n ? s + 1 : n, want_down = s > 0 ? s - 1 : 0;
            CHECK(java_step(android_volume_steps(v, 1, n), n) == want_up, "n=%d: up from Android's step %d", n, s);
            CHECK(java_step(android_volume_steps(v, -1, n), n) == want_down, "n=%d: down from Android's step %d", n, s);
            CHECK(java_step(android_volume_steps(canon, 1, n), n) == want_up, "n=%d: up from step %d", n, s);
            CHECK(java_step(android_volume_steps(canon, -1, n), n) == want_down, "n=%d: down from step %d", n, s);
        }
        /* any other saved volume (e.g. from the old 1 dB presses): up never
         * lowers it, down never raises it, at most 2 steps either way, and
         * the result is a step's own volume */
        for (int v = -99; v <= 0; v++)
        {
            int up = android_volume_steps(v, 1, n), down = android_volume_steps(v, -1, n);
            int cur = java_step(v, n);
            CHECK(up >= v && down <= v, "n=%d v=%d: up %d, down %d", n, v, up, down);
            CHECK(java_step(up, n) - cur <= 2 && cur - java_step(down, n) <= 2,
                  "n=%d v=%d: step %d -> up %d / down %d", n, v, cur, java_step(up, n), java_step(down, n));
            CHECK(up == (99 * java_step(up, n)) / n - 99, "n=%d v=%d: up lands on a step's volume", n, v);
        }
        /* 15 presses go from silence to full volume and back */
        int v = -99;
        for (int k = 0; k < n; k++) v = android_volume_steps(v, 1, n);
        CHECK(v == 0, "n=%d: %d presses up from silence end at %d", n, n, v);
        for (int k = 0; k < n; k++) v = android_volume_steps(v, -1, n);
        CHECK(v == -99, "n=%d: %d presses down end at %d", n, n, v);
    }
    CHECK(android_volume_steps(-40, 1, 0) == -39, "no step count: 1 dB as before");
    printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
