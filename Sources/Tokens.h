#pragma once
#include <Accelerate/Accelerate.h>
#include <math.h>
#include <stdint.h>

enum { MK_TOKEN_COUNT = 5049 };

static inline int32_t mk_best_token(const float *scores) {
    // vDSP can choose a different index when a row contains NaNs.
    int has_nan = 0;
    for (int i = 0; i < MK_TOKEN_COUNT; i++) has_nan |= isnan(scores[i]);
    if (has_nan) {
        int best = 0;
        for (int i = 1; i < MK_TOKEN_COUNT; i++) if (scores[i] > scores[best]) best = i;
        return best;
    }

    float value;
    vDSP_Length index;
    vDSP_maxvi(scores, 1, &value, &index, MK_TOKEN_COUNT);
    return (int32_t)index;
}
