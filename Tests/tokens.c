// mkdir -p .build && xcrun clang -O2 Tests/tokens.c -framework Accelerate -o .build/tokens && .build/tokens
#include "../Sources/Tokens.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    float scores[MK_TOKEN_COUNT];
    for (int i = 0; i < MK_TOKEN_COUNT; i++) scores[i] = -10;
    assert(mk_best_token(scores) == 0);

    for (int i = 0; i < MK_TOKEN_COUNT; i++) {
        scores[i] = -1;
        assert(mk_best_token(scores) == i);
        scores[i] = -10;
    }

    const int last = MK_TOKEN_COUNT - 1;
    scores[last] = scores[13] = -1;
    assert(mk_best_token(scores) == 13);
    scores[13] = -INFINITY;
    assert(mk_best_token(scores) == last);
    scores[42] = NAN;
    assert(mk_best_token(scores) == last);
    scores[0] = NAN;
    assert(mk_best_token(scores) == 0);
    puts("Token positions, ties, infinities and NaNs passed");
}
