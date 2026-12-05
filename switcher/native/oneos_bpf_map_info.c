/*
 * Read-only query of a short allowlist of pinned BPF maps.
 *
 * This helper only uses BPF_OBJ_GET and BPF_OBJ_GET_INFO_BY_FD. It does not
 * create, update, pin, attach, detach, or remove BPF objects.
 */
#include <errno.h>
#include <linux/bpf.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

static long bpf_call(int command, union bpf_attr *attr) {
    return syscall(__NR_bpf, command, attr, sizeof(*attr));
}

static const char *map_type_name(uint32_t type) {
    switch (type) {
        case BPF_MAP_TYPE_ARRAY: return "ARRAY";
        case BPF_MAP_TYPE_HASH: return "HASH";
        case BPF_MAP_TYPE_PERCPU_ARRAY: return "PERCPU_ARRAY";
        case BPF_MAP_TYPE_PERCPU_HASH: return "PERCPU_HASH";
        case BPF_MAP_TYPE_SK_STORAGE: return "SK_STORAGE";
        case BPF_MAP_TYPE_RINGBUF: return "RINGBUF";
        default: return "OTHER";
    }
}

static int inspect(const char *path) {
    union bpf_attr attr;
    memset(&attr, 0, sizeof(attr));
    attr.pathname = (uint64_t)(uintptr_t)path;
    attr.file_flags = BPF_F_RDONLY;
    long fd = bpf_call(BPF_OBJ_GET, &attr);
    if (fd < 0) {
        int error = errno;
        printf("pin=%s status=unavailable errno=%d error=%s\n", path, error,
               strerror(error));
        return 0;
    }

    struct bpf_map_info info;
    memset(&info, 0, sizeof(info));
    memset(&attr, 0, sizeof(attr));
    attr.info.bpf_fd = (uint32_t)fd;
    attr.info.info_len = sizeof(info);
    attr.info.info = (uint64_t)(uintptr_t)&info;
    long result = bpf_call(BPF_OBJ_GET_INFO_BY_FD, &attr);
    if (result < 0) {
        int error = errno;
        printf("pin=%s status=info_error errno=%d error=%s\n", path, error,
               strerror(error));
        close((int)fd);
        return 0;
    }

    printf("pin=%s status=ok type=%u type_name=%s key_size=%u value_size=%u "
           "max_entries=%u map_flags=0x%x id=%u btf_id=%u "
           "btf_key_type_id=%u btf_value_type_id=%u\n",
           path, info.type, map_type_name(info.type), info.key_size,
           info.value_size, info.max_entries, info.map_flags, info.id,
           info.btf_id, info.btf_key_type_id, info.btf_value_type_id);
    close((int)fd);
    return 0;
}

int main(void) {
    static const char *const pins[] = {
        "/sys/fs/bpf/netd_shared/map_netd_sk_storage",
        "/sys/fs/bpf/netd_shared/map_netd_l4s_accecn_enabled_map",
        "/sys/fs/bpf/netd_shared/map_netd_tcp_metrics_ringbuf",
    };
    for (size_t i = 0; i < sizeof(pins) / sizeof(pins[0]); ++i) inspect(pins[i]);
    return 0;
}
