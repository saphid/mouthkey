#pragma once
#include <stdint.h>
void *mk_open(const char *path, char *err);
int mk_run(void *model, const float *pixels, int frames, int32_t *ids, char *err);
void mk_close(void *model);
