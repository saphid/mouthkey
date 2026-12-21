#include "Runtime.h"
#include <onnxruntime_c_api.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    const OrtApi *api;
    OrtEnv *env;
    OrtSession *session;
    OrtMemoryInfo *memory;
} Model;

#define CHECK(call) do { \
    OrtStatus *status = api->call; \
    if (status) { \
        snprintf(err, 512, "%s", api->GetErrorMessage(status)); \
        api->ReleaseStatus(status); \
        goto failure; \
    } \
} while(0)

void mk_close(void *ptr) {
    Model *m = ptr;
    if (!m) return;
    m->api->ReleaseSession(m->session);
    m->api->ReleaseMemoryInfo(m->memory);
    m->api->ReleaseEnv(m->env);
    free(m);
}

void *mk_open(const char *path, char *err) {
    const OrtApi *api = OrtGetApiBase()->GetApi(ORT_API_VERSION);
    Model *m = calloc(1, sizeof(Model));
    if (!api || !m) {
        snprintf(err, 512, "Could not start ONNX Runtime.");
        free(m);
        return NULL;
    }
    m->api = api;
    OrtSessionOptions *opts = NULL;
    CHECK(CreateEnv(ORT_LOGGING_LEVEL_ERROR, "MouthKey", &m->env));
    CHECK(CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &m->memory));
    CHECK(CreateSessionOptions(&opts));
    CHECK(SetIntraOpNumThreads(opts, 4));
    CHECK(SetInterOpNumThreads(opts, 1));
    CHECK(AddSessionConfigEntry(opts, "session.intra_op.allow_spinning", "0"));
    CHECK(CreateSession(m->env, path, opts, &m->session));
    api->ReleaseSessionOptions(opts);
    return m;
failure:
    api->ReleaseSessionOptions(opts);
    mk_close(m);
    return NULL;
}

int mk_run(void *ptr, const float *pixels, int frames, int32_t *ids, char *err) {
    if (frames<1 || frames>500 || !ptr) return 0;
    Model *m = ptr;
    const OrtApi *api = m->api;
    int ok = 0;
    OrtValue *in = NULL, *out = NULL;
    OrtTensorTypeAndShapeInfo *shape = NULL;
    int64_t dims[] = {1, 1, frames, 88, 88};
    const char *input = "video", *output = "log_probs";
    CHECK(CreateTensorWithDataAsOrtValue(m->memory, (void *)pixels, frames*88*88*sizeof(float),
          dims, 5, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &in));
    const OrtValue *inputs[] = {in};
    CHECK(Run(m->session, NULL, &input, inputs, 1, &output, 1, &out));
    CHECK(GetTensorTypeAndShape(out, &shape));
    size_t count;
    ONNXTensorElementDataType type;
    CHECK(GetTensorShapeElementCount(shape, &count));
    CHECK(GetTensorElementType(shape, &type));
    if (count != (size_t)frames*5049 || type != ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT) {
        snprintf(err, 512, "Unexpected model output.");
        goto failure;
    }
    float *scores;
    CHECK(GetTensorMutableData(out, (void **)&scores));
    for (int t = 0; t < frames; ++t, scores += 5049) {
        int best = 0;
        for (int i = 1; i<5049; i++) if (scores[i] > scores[best]) best = i;
        ids[t] = best;
    }
    ok = 1;
failure:
    api->ReleaseTensorTypeAndShapeInfo(shape);
    api->ReleaseValue(in);
    api->ReleaseValue(out);
    return ok;
}
