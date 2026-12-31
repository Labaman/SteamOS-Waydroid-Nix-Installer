// Avoid triggering a connector probe.
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <xf86drmMode.h>

int main(int argc, char **argv) {
    if (argc != 3) return 1;
    int fd = open(argv[1], O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 1;
    drmModeConnector *conn = drmModeGetConnectorCurrent(fd, strtoul(argv[2], NULL, 10));
    if (!conn) {
        close(fd);
        return 1;
    }
    for (int i = 0; i < conn->count_modes; ++i) {
        drmModeModeInfo *m = &conn->modes[i];
        if (m->type & DRM_MODE_TYPE_PREFERRED) {
            printf("preferred %ux%u\n", m->hdisplay, m->vdisplay);
            break;
        }
    }
    drmModeEncoder *enc = conn->encoder_id ? drmModeGetEncoder(fd, conn->encoder_id) : NULL;
    if (enc) {
        drmModeCrtc *crtc = enc->crtc_id ? drmModeGetCrtc(fd, enc->crtc_id) : NULL;
        if (crtc) {
            if (crtc->mode_valid)
                printf("current %ux%u\n", crtc->mode.hdisplay, crtc->mode.vdisplay);
            drmModeFreeCrtc(crtc);
        }
        drmModeFreeEncoder(enc);
    }
    drmModeFreeConnector(conn);
    close(fd);
    return 0;
}
