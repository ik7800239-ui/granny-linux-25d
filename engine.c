#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define TEX_SZ 64
#define NUM_TEX 9

typedef struct {
    float x;
    float y;
    float type;     /* 1=Granny, 2=ItemGold, 3=ItemRed, 4=ItemCyan, 5=HideSpot */
    float scale;
    float visible;
    float anim;
} Sprite;

static uint8_t g_tex[NUM_TEX][TEX_SZ][TEX_SZ][3];
static int g_tex_ready = 0;

static inline uint8_t clamp_u8(int v) {
    return (uint8_t)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static uint32_t hash_u32(int x, int y, int seed) {
    uint32_t h = (uint32_t)(x * 374761393u + y * 668265263u + seed * 1442695041u);
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}

static void init_textures(void) {
    if (g_tex_ready) return;
    g_tex_ready = 1;

    for (int t = 0; t < NUM_TEX; t++) {
        for (int y = 0; y < TEX_SZ; y++) {
            for (int x = 0; x < TEX_SZ; x++) {
                int n = (int)(hash_u32(x, y, t + 11) % 24) - 12;
                int r = 55, g = 45, b = 38;

                if (t == 1) {
                    /* Aged hallway wood / grime wallpaper */
                    int stripe = ((x % 16) == 0) ? -18 : 0;
                    int grain = (int)(sinf((float)y * 0.35f + (float)(x / 8)) * 8.0f);
                    int grime = (y > 46) ? -(y - 46) * 2 : 0;
                    r = 88 + stripe + grain + grime + n;
                    g = 72 + stripe + grain + grime + n;
                    b = 54 + stripe + grain + grime + n;
                } else if (t == 2) {
                    /* Cracked dark basement stone / brick */
                    int row = y / 16;
                    int bx = (x + (row % 2) * 16) % 32;
                    int mortar = ((y % 16) == 0 || bx == 0) ? -28 : 0;
                    r = 68 + mortar + n;
                    g = 68 + mortar + n;
                    b = 74 + mortar + n;
                } else if (t == 3) {
                    /* Room wooden door with brass handle */
                    int border = (x < 4 || x >= TEX_SZ - 4 || y < 3) ? -22 : 0;
                    int panel = ((x > 10 && x < TEX_SZ - 10) && ((y > 8 && y < 28) || (y > 34 && y < 56))) ? -12 : 0;
                    r = 96 + border + panel + n / 2;
                    g = 60 + border + panel + n / 2;
                    b = 34 + border + panel + n / 2;
                    if (x >= 49 && x <= 54 && y >= 31 && y <= 35) {
                        r = 215; g = 180; b = 70; /* Brass knob */
                    }
                } else if (t == 4) {
                    /* Front Exit Door (Heavy reinforced red-oak with padlock frame) */
                    int frame = (x < 6 || x >= TEX_SZ - 6 || y < 5) ? -25 : 0;
                    int bar = (y >= 20 && y <= 24) || (y >= 40 && y <= 44);
                    r = (bar ? 70 : 122) + frame + n / 2;
                    g = (bar ? 72 : 34) + frame + n / 2;
                    b = (bar ? 78 : 28) + frame + n / 2;
                    if (x >= 28 && x <= 36 && y >= 28 && y <= 38) {
                        r = 225; g = 185; b = 45; /* Center padlock */
                    }
                } else if (t == 5) {
                    /* Bloody scratched horror hallway wall */
                    r = 82 + n;
                    g = 66 + n;
                    b = 58 + n;
                    if ((x >= 18 && x <= 20 && y >= 14 && y <= 44) ||
                        (x >= 25 && x <= 27 && y >= 16 && y <= 46) ||
                        (x >= 32 && x <= 34 && y >= 18 && y <= 42)) {
                        r = 128; g = 16; b = 18;
                    }
                } else if (t == 6) {
                    /* Hiding Wardrobe / Cabinet */
                    int gap = (x >= 30 && x <= 33) ? -35 : 0;
                    int slat = ((y % 4 == 0) && x > 10 && x < 54 && y > 10 && y < 54) ? -14 : 0;
                    r = 76 + gap + slat + n / 2;
                    g = 48 + gap + slat + n / 2;
                    b = 30 + gap + slat + n / 2;
                    if ((x == 26 || x == 37) && y >= 30 && y <= 33) {
                        r = 210; g = 190; b = 120;
                    }
                } else if (t == 7) {
                    /* Kitchen tiled wall */
                    int tile = (((x / 16) + (y / 16)) % 2 == 0) ? 14 : -10;
                    int grout = ((x % 16 == 0) || (y % 16 == 0)) ? -20 : 0;
                    r = 84 + tile + grout + n / 2;
                    g = 90 + tile + grout + n / 2;
                    b = 80 + tile + grout + n / 2;
                } else if (t == 8) {
                    /* Locked/Barred basement gate */
                    int bar = (x % 12 < 3 || y == 16 || y == 48);
                    r = bar ? 58 : 22;
                    g = bar ? 54 : 18;
                    b = bar ? 56 : 20;
                } else {
                    r = 55 + n; g = 50 + n; b = 45 + n;
                }

                g_tex[t][y][x][0] = clamp_u8(r);
                g_tex[t][y][x][1] = clamp_u8(g);
                g_tex[t][y][x][2] = clamp_u8(b);
            }
        }
    }
}

void render_frame(
    uint8_t *rgb_out, int w, int h,
    const int *map, int mw, int mh,
    float px, float py, float pdir, float pitch_px,
    float flashlight_on, float battery, float terror_pulse, float hurt_flash,
    const Sprite *sprites, int n_sprites
) {
    if (!rgb_out || !map || w <= 0 || h <= 0 || mw <= 0 || mh <= 0) return;
    init_textures();

    float dirx = cosf(pdir);
    float diry = sinf(pdir);
    float fov = 0.66f;
    float planex = -diry * fov;
    float planey = dirx * fov;

    int horizon = h / 2 + (int)pitch_px;
    if (horizon < 10) horizon = 10;
    if (horizon > h - 10) horizon = h - 10;

    float fl_power = (flashlight_on > 0.5f) ? (0.45f + 0.55f * (battery > 0.05f ? battery : 0.25f)) : 0.14f;

    /* 1. Ceiling & Floor shading */
    for (int y = 0; y < h; y++) {
        uint8_t cr, cg, cb;
        if (y < horizon) {
            float d = (float)(horizon - y) / (float)horizon;
            float lit = 0.08f + (1.0f - d) * 0.18f * fl_power;
            cr = clamp_u8((int)(24 * lit + 6));
            cg = clamp_u8((int)(20 * lit + 5));
            cb = clamp_u8((int)(24 * lit + 7));
        } else {
            float d = (float)(y - horizon + 1) / (float)(h - horizon);
            float plank = ((y % 11) < 2) ? 0.78f : 1.0f;
            float lit = (0.10f + d * 0.85f * fl_power) * plank;
            cr = clamp_u8((int)(46 * lit + 5));
            cg = clamp_u8((int)(34 * lit + 4));
            cb = clamp_u8((int)(24 * lit + 3));
        }
        uint8_t *row = rgb_out + (y * w * 3);
        for (int x = 0; x < w; x++) {
            float cx = fabsf((float)x / (float)w - 0.5f) * 2.0f;
            float beam = (flashlight_on > 0.5f) ? fmaxf(0.30f, 1.0f - cx * cx * 0.65f) : 0.45f;
            row[x * 3 + 0] = clamp_u8((int)(cr * beam));
            row[x * 3 + 1] = clamp_u8((int)(cg * beam));
            row[x * 3 + 2] = clamp_u8((int)(cb * beam));
        }
    }

    float *zbuf = (float *)malloc((size_t)w * sizeof(float));
    if (!zbuf) return;

    /* 2. Raycast walls */
    for (int x = 0; x < w; x++) {
        float camx = 2.0f * (float)x / (float)w - 1.0f;
        float rdx = dirx + planex * camx;
        float rdy = diry + planey * camx;

        int mx = (int)floorf(px);
        int my = (int)floorf(py);

        float ddx = (rdx == 0.0f) ? 1e30f : fabsf(1.0f / rdx);
        float ddy = (rdy == 0.0f) ? 1e30f : fabsf(1.0f / rdy);

        int stepx, stepy;
        float sdx, sdy;
        if (rdx < 0) {
            stepx = -1;
            sdx = (px - (float)mx) * ddx;
        } else {
            stepx = 1;
            sdx = ((float)mx + 1.0f - px) * ddx;
        }
        if (rdy < 0) {
            stepy = -1;
            sdy = (py - (float)my) * ddy;
        } else {
            stepy = 1;
            sdy = ((float)my + 1.0f - py) * ddy;
        }

        int hit = 0, side = 0, tile = 1;
        for (int step = 0; step < 48; step++) {
            if (sdx < sdy) {
                sdx += ddx;
                mx += stepx;
                side = 0;
            } else {
                sdy += ddy;
                my += stepy;
                side = 1;
            }
            if (mx < 0 || my < 0 || mx >= mw || my >= mh) {
                tile = 2;
                hit = 1;
                break;
            }
            int cell = map[my * mw + mx];
            if (cell > 0 && cell < 10) {
                tile = cell;
                hit = 1;
                break;
            }
        }

        float pdist = 12.0f;
        if (hit) {
            pdist = (side == 0) ? (sdx - ddx) : (sdy - ddy);
            if (pdist < 0.08f) pdist = 0.08f;
        }
        zbuf[x] = pdist;

        int line_h = (int)((float)h / pdist);
        int draw_start = -line_h / 2 + horizon;
        int draw_end = line_h / 2 + horizon;
        if (draw_start < 0) draw_start = 0;
        if (draw_end >= h) draw_end = h - 1;

        float wallx = (side == 0) ? (py + pdist * rdy) : (px + pdist * rdx);
        wallx -= floorf(wallx);
        int tx = (int)(wallx * (float)TEX_SZ);
        if ((side == 0 && rdx > 0) || (side == 1 && rdy < 0)) tx = TEX_SZ - tx - 1;
        if (tx < 0) tx = 0;
        if (tx >= TEX_SZ) tx = TEX_SZ - 1;

        int tex_id = (tile >= 1 && tile < NUM_TEX) ? tile : 1;

        /* Flashlight cone + distance darkness */
        float radial = fabsf(camx);
        float cone = (flashlight_on > 0.5f) ? fmaxf(0.16f, 1.05f - radial * radial * 0.72f) : 0.25f;
        float dist_atten = 1.0f / (1.0f + pdist * pdist * (flashlight_on > 0.5f ? 0.09f : 0.28f));
        float side_shade = (side == 1) ? 0.78f : 1.0f;
        float shade = cone * dist_atten * side_shade * (0.45f + 0.75f * fl_power);
        if (shade > 1.25f) shade = 1.25f;

        float step_ty = (float)TEX_SZ / (float)(line_h > 0 ? line_h : 1);
        float tex_pos = ((float)draw_start - (float)horizon + (float)line_h * 0.5f) * step_ty;

        for (int y = draw_start; y <= draw_end; y++) {
            int ty = ((int)tex_pos) & (TEX_SZ - 1);
            tex_pos += step_ty;
            uint8_t tr = g_tex[tex_id][ty][tx][0];
            uint8_t tg = g_tex[tex_id][ty][tx][1];
            uint8_t tb = g_tex[tex_id][ty][tx][2];

            int idx = (y * w + x) * 3;
            rgb_out[idx + 0] = clamp_u8((int)((float)tr * shade));
            rgb_out[idx + 1] = clamp_u8((int)((float)tg * shade));
            rgb_out[idx + 2] = clamp_u8((int)((float)tb * shade));
        }
    }

    /* 3. Sort & draw sprites far-to-near */
    if (sprites && n_sprites > 0) {
        int *order = (int *)malloc((size_t)n_sprites * sizeof(int));
        float *sdist = (float *)malloc((size_t)n_sprites * sizeof(float));
        if (order && sdist) {
            for (int i = 0; i < n_sprites; i++) {
                order[i] = i;
                float dx = sprites[i].x - px;
                float dy = sprites[i].y - py;
                sdist[i] = dx * dx + dy * dy;
            }
            for (int i = 0; i < n_sprites - 1; i++) {
                for (int j = i + 1; j < n_sprites; j++) {
                    if (sdist[order[j]] > sdist[order[i]]) {
                        int tmp = order[i];
                        order[i] = order[j];
                        order[j] = tmp;
                    }
                }
            }

            float inv_det = 1.0f / (planex * diry - dirx * planey);
            for (int si = 0; si < n_sprites; si++) {
                const Sprite *sp = &sprites[order[si]];
                if (sp->visible < 0.5f) continue;

                float sx = sp->x - px;
                float sy = sp->y - py;
                float tx_cam = inv_det * (diry * sx - dirx * sy);
                float ty_cam = inv_det * (-planey * sx + planex * sy);
                if (ty_cam <= 0.12f) continue;

                int screen_x = (int)(((float)w * 0.5f) * (1.0f + tx_cam / ty_cam));
                float sc = (sp->scale > 0.1f) ? sp->scale : 1.0f;
                int sp_h = abs((int)(((float)h / ty_cam) * sc));
                int sp_w = sp_h;
                int v_shift = (int)(((1.0f - sc) * 0.5f * (float)h) / ty_cam);

                int y0 = -sp_h / 2 + horizon + v_shift;
                int y1 = sp_h / 2 + horizon + v_shift;
                int x0 = -sp_w / 2 + screen_x;
                int x1 = sp_w / 2 + screen_x;
                if (x0 >= w || x1 < 0 || y0 >= h || y1 < 0) continue;

                int cx0 = x0 < 0 ? 0 : x0;
                int cx1 = x1 >= w ? w - 1 : x1;
                int cy0 = y0 < 0 ? 0 : y0;
                int cy1 = y1 >= h ? h - 1 : y1;

                int stype = (int)(sp->type + 0.5f);
                float dist_l = 1.0f / (1.0f + ty_cam * ty_cam * 0.08f);
                float sway = sinf(sp->anim * 6.0f) * 0.06f;

                for (int x = cx0; x <= cx1; x++) {
                    if (ty_cam >= zbuf[x]) continue;
                    float u = (float)(x - x0) / (float)(sp_w > 0 ? sp_w : 1);

                    for (int y = cy0; y <= cy1; y++) {
                        float v = (float)(y - y0) / (float)(sp_h > 0 ? sp_h : 1);
                        int pr = -1, pg = -1, pb = -1;

                        if (stype == 1) {
                            /* GRANNY SPRITE: Creepy gray hair bun, pale corpse head, glowing eyes, bloody tattered dress + bat */
                            float ux = u + sway * (1.0f - v);
                            /* Hair bun */
                            float bun = (ux - 0.50f) * (ux - 0.50f) + (v - 0.08f) * (v - 0.08f);
                            float head = (ux - 0.50f) * (ux - 0.50f) * 1.4f + (v - 0.22f) * (v - 0.22f);
                            if (bun < 0.008f) {
                                pr = 155; pg = 155; pb = 160;
                            } else if (head < 0.017f) {
                                /* Pale skull face */
                                pr = 195; pg = 188; pb = 175;
                                /* Hollow glowing sunken eyes */
                                float e1 = (ux - 0.44f) * (ux - 0.44f) + (v - 0.20f) * (v - 0.20f);
                                float e2 = (ux - 0.56f) * (ux - 0.56f) + (v - 0.20f) * (v - 0.20f);
                                if (e1 < 0.0014f || e2 < 0.0014f) {
                                    pr = 255; pg = 40; pb = 30;
                                } else if (fabsf(ux - 0.50f) < 0.055f && v > 0.27f && v < 0.32f) {
                                    pr = 30; pg = 5; pb = 5; /* Grinning mouth */
                                }
                            } else if (v >= 0.34f && v <= 0.94f && fabsf(ux - 0.50f) < (0.14f + (v - 0.34f) * 0.22f)) {
                                /* Tattered bloody nightgown */
                                int blotch = ((int)(ux * 21) + (int)(v * 19)) % 7 == 0;
                                pr = blotch ? 120 : 145;
                                pg = blotch ? 18 : 138;
                                pb = blotch ? 18 : 126;
                            } else if (ux > 0.63f && ux < 0.72f && v >= 0.22f && v <= 0.62f) {
                                /* Wooden baseball bat */
                                pr = 115; pg = 72; pb = 34;
                            }
                        } else if (stype >= 2 && stype <= 4) {
                            /* Collectible Key / Tool / Fuse orb */
                            float bob = sinf(sp->anim * 3.5f) * 0.08f;
                            float d2 = (u - 0.5f) * (u - 0.5f) + (v - 0.5f - bob) * (v - 0.5f - bob);
                            if (d2 < 0.10f) {
                                float ring = d2 > 0.055f ? 0.75f : 1.15f;
                                if (stype == 2) { pr = (int)(245 * ring); pg = (int)(198 * ring); pb = (int)(45 * ring); }
                                if (stype == 3) { pr = (int)(230 * ring); pg = (int)(75 * ring); pb = (int)(65 * ring); }
                                if (stype == 4) { pr = (int)(70 * ring); pg = (int)(210 * ring); pb = (int)(245 * ring); }
                            }
                        } else if (stype == 5) {
                            /* Wardrobe / Bed Hide marker */
                            if (fabsf(u - 0.5f) < 0.18f && fabsf(v - 0.5f) < 0.18f) {
                                pr = 90; pg = 220; pb = 140;
                            }
                        }

                        if (pr >= 0) {
                            float lit = (stype == 1) ? fmaxf(0.35f, dist_l * (0.65f + 0.55f * fl_power)) : fmaxf(0.65f, dist_l);
                            int idx = (y * w + x) * 3;
                            rgb_out[idx + 0] = clamp_u8((int)(pr * lit));
                            rgb_out[idx + 1] = clamp_u8((int)(pg * lit));
                            rgb_out[idx + 2] = clamp_u8((int)(pb * lit));
                        }
                    }
                }
            }
        }
        free(order);
        free(sdist);
    }

    /* 4. Horror Terror / Hurt Red Vignette overlay */
    if (terror_pulse > 0.02f || hurt_flash > 0.02f) {
        for (int y = 0; y < h; y++) {
            float vy = (float)y / (float)h - 0.5f;
            for (int x = 0; x < w; x++) {
                float vx = (float)x / (float)w - 0.5f;
                float edge = fminf(1.0f, (vx * vx + vy * vy) * 2.2f);
                float red_add = hurt_flash * 165.0f + terror_pulse * edge * 110.0f;
                if (red_add > 2.0f) {
                    int idx = (y * w + x) * 3;
                    rgb_out[idx + 0] = clamp_u8((int)rgb_out[idx + 0] + (int)red_add);
                    rgb_out[idx + 1] = clamp_u8((int)(rgb_out[idx + 1] * (1.0f - 0.45f * hurt_flash)));
                    rgb_out[idx + 2] = clamp_u8((int)(rgb_out[idx + 2] * (1.0f - 0.45f * hurt_flash)));
                }
            }
        }
    }

    free(zbuf);
}
