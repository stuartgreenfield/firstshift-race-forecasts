/* FirstShift Solent trial: 2D depth-averaged shallow-water model on the EMODnet grid (FORECASTS window, 18 Dec 2026).
   Arakawa C grid on latitude-longitude; forward-backward time stepping; upwind advection; Manning bed friction (implicit);
   Coriolis; wetting and drying; open edges driven by nudging towards Copernicus NW Shelf 15-minute sea level and currents.
   Inputs in run/: hdr.json values passed on the command line, h.bin, bcells.bin, bw.bin, bdata.bin.
   Output: run/out.bin, frames of int16 [eta mm, u mm/s, v mm/s] at cell centres every OUTDT seconds from OUT0.  */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>

#define G 9.81
#define R 6371000.0
#define DMIN 0.02
/* 26 Dec 2026: second-order advection (monotonised-central limiter) and Smagorinsky viscosity, switched by SWE_ADV=2 (config "adv": 2); off for every other area */
static inline double mc(double a, double b) { if (a * b <= 0) return 0; double s = a > 0 ? 1 : -1; a = fabs(a); b = fabs(b); return s * fmin(0.5 * (a + b), 2 * fmin(a, b)); }
/* derivative times dx for flow from the a side: a, b, c upstream to here, d downstream */
static inline double up2(double a, double b, double c, double d) { return (c + 0.5 * mc(c - b, d - c)) - (b + 0.5 * mc(b - a, c - b)); }
#define LANDH -5.0

int main(int argc, char **argv) {
  if (argc < 13) { fprintf(stderr, "usage: swe ny nx lat0 dlat dlon nb nt bdt t_end_s dt out0_s outdt_s [manning]\n"); return 1; }
  int ny = atoi(argv[1]), nx = atoi(argv[2]); double lat0 = atof(argv[3]), dlat = atof(argv[4]), dlon = atof(argv[5]);
  int nb = atoi(argv[6]), nt = atoi(argv[7]); double bdt = atof(argv[8]), tend = atof(argv[9]), dt = atof(argv[10]);
  double out0 = atof(argv[11]), outdt = atof(argv[12]); double mann = argc > 13 ? atof(argv[13]) : 0.025; double toff = argc > 14 ? atof(argv[14]) : 0.0;   /* edge data taken this many seconds later (corrects a late edge tide) */
  size_t N = (size_t)ny * nx;
  float *hf = malloc(N * 4); FILE *f = fopen("run/h.bin", "rb"); fread(hf, 4, N, f); fclose(f);
  int *bc = malloc((size_t)nb * 8); f = fopen("run/bcells.bin", "rb"); fread(bc, 4, (size_t)nb * 2, f); fclose(f);
  float *bw = malloc((size_t)nb * 4); f = fopen("run/bw.bin", "rb"); fread(bw, 4, nb, f); fclose(f);
  float *bo = calloc(nb, 4); { FILE *fb = fopen("run/boff.bin", "rb"); if (fb) { if (fread(bo, 4, nb, fb)) {} fclose(fb); } }   /* per edge cell time offset, s (optional) */
  /* 20 Dec 2026: optional run/mann.bin, float32 per cell, Manning n by sea-bed type (prep.py from EMODnet seabed substrate); the [manning]
     argument then scales it (argument / 0.025), so 0.025 uses the map as it is and 0.020 makes every cell 20 per cent smoother */
  float *mn = NULL; { FILE *fm = fopen("run/mann.bin", "rb"); if (fm) { mn = malloc(N * 4); if (fread(mn, 4, N, fm) != (size_t)N) { free(mn); mn = NULL; } fclose(fm); } }
  double mmul = mann / 0.025; if (mn) fprintf(stderr, "Manning from run/mann.bin, scaled by %.3f\n", mmul);
  float *bd = malloc((size_t)nt * 3 * nb * 4); f = fopen("run/bdata.bin", "rb"); fread(bd, 4, (size_t)nt * 3 * nb, f); fclose(f);
  double *h = malloc(N * 8), *eta = calloc(N, 8), *u = calloc((size_t)ny * (nx + 1), 8), *v = calloc((size_t)(ny + 1) * nx, 8);
  double *un = calloc((size_t)ny * (nx + 1), 8), *vn = calloc((size_t)(ny + 1) * nx, 8);
  char *land = malloc(N);
  double *dx = malloc(ny * 8), *cs = malloc(ny * 8), *csv = malloc((ny + 1) * 8), *fc = malloc(ny * 8);
  double dy = R * dlat * M_PI / 180;
  for (int j = 0; j < ny; j++) { double la = (lat0 + j * dlat) * M_PI / 180; cs[j] = cos(la); dx[j] = R * cs[j] * dlon * M_PI / 180; fc[j] = 2 * 7.2921e-5 * sin(la); }
  for (int j = 0; j <= ny; j++) csv[j] = cos((lat0 + (j - 0.5) * dlat) * M_PI / 180);
  for (size_t k = 0; k < N; k++) { h[k] = hf[k]; land[k] = hf[k] <= LANDH; }
  /* start flat at the mean boundary level, dry cells at their bed */
  double m = 0; for (int b = 0; b < nb; b++) m += bd[b]; m /= nb;
  for (size_t k = 0; k < N; k++) eta[k] = land[k] ? 0 : fmax(m, -h[k]);
  /* 26 Dec 2026: SWE_NOPEN=1 opens the north edge as the south one is; it was always a wall, though most coastal areas have open water there */
  int A2 = getenv("SWE_ADV") && atoi(getenv("SWE_ADV")) == 2; if (A2) fprintf(stderr, "advection: second order\n");
  int NO = getenv("SWE_NOPEN") && atoi(getenv("SWE_NOPEN")); fprintf(stderr, "north edge %s\n", NO ? "open" : "closed");
  double nu = 2.0;   /* horizontal viscosity m2/s */
  short *frame = malloc(N * 3 * 2); FILE *fo = fopen("run/out.bin", "wb"); int nout = 0; double nextout = out0;
  /* optional points: run/pts.bin int32 pairs (j,i); every 300 s from out0 write float32 [eta,u,v] per point to run/pts_out.bin */
  int np_ = 0; int *pts = NULL; FILE *fp = fopen("run/pts.bin", "rb"), *fpo = NULL; double nextpt = out0;
  if (fp) { fseek(fp, 0, SEEK_END); np_ = ftell(fp) / 8; rewind(fp); pts = malloc(np_ * 8); if (fread(pts, 4, np_ * 2, fp)) {} fclose(fp); fpo = fopen("run/pts_out.bin", "wb"); }
  long steps = (long)(tend / dt);
#define E(j,i) eta[(size_t)(j)*nx+(i)]
#define H(j,i) h[(size_t)(j)*nx+(i)]
#define L(j,i) land[(size_t)(j)*nx+(i)]
#define U(j,i) u[(size_t)(j)*(nx+1)+(i)]
#define V(j,i) v[(size_t)(j)*nx+(i)]
#define D(j,i) (E(j,i)+H(j,i))
  for (long s = 0; s <= steps; s++) {
    double t = s * dt;
    /* ---- momentum: u faces (between cells i-1 and i), interior faces only ---- */
    #pragma omp parallel for schedule(static)
    for (int j = 0; j < ny; j++) for (int i = 1; i < nx; i++) {
      size_t q = (size_t)j * (nx + 1) + i;
      if (L(j,i-1) || L(j,i)) { un[q] = 0; continue; }
      double eL = E(j,i-1), eR = E(j,i), bL = -H(j,i-1), bR = -H(j,i);
      if (fmax(eL, eR) < fmax(bL, bR) + DMIN) { un[q] = 0; continue; }
      double uc = U(j,i), vb = 0.25 * (V(j,i-1) + V(j,i) + V(j+1,i-1) + V(j+1,i));
      double adv = 0;
      if (uc > 0) adv += uc * (uc - U(j,i-1)) / dx[j]; else adv += uc * (U(j,i+1) - uc) / dx[j];
      if (vb > 0 && j > 0) adv += vb * (uc - U(j-1,i)) / dy; else if (vb < 0 && j < ny - 1) adv += vb * (U(j+1,i) - uc) / dy;
      double nuu = nu;
      if (A2) {
        adv = 0;
        if (uc > 0) adv += uc * (i > 1 ? up2(U(j,i-2), U(j,i-1), uc, U(j,i+1)) : uc - U(j,i-1)) / dx[j]; else adv -= uc * (i < nx - 1 ? up2(U(j,i+2), U(j,i+1), uc, U(j,i-1)) : uc - U(j,i+1)) / dx[j];
        if (vb > 0 && j > 0) adv += vb * (j > 1 && j < ny - 1 ? up2(U(j-2,i), U(j-1,i), uc, U(j+1,i)) : uc - U(j-1,i)) / dy; else if (vb < 0 && j < ny - 1) adv -= vb * (j < ny - 2 && j > 0 ? up2(U(j+2,i), U(j+1,i), uc, U(j-1,i)) : uc - U(j+1,i)) / dy;
        double ux = 0.5 * (U(j,i+1) - U(j,i-1)) / dx[j], uy = (j > 0 && j < ny - 1) ? 0.5 * (U(j+1,i) - U(j-1,i)) / dy : 0, vx = 0.5 * (V(j,i) + V(j+1,i) - V(j,i-1) - V(j+1,i-1)) / dx[j], vy = 0.5 * (V(j+1,i-1) + V(j+1,i) - V(j,i-1) - V(j,i)) / dy;
        nuu += 0.0225 * dx[j] * dy * sqrt(2 * ux * ux + 2 * vy * vy + (uy + vx) * (uy + vx)) + 0.5 * dt * (uc * uc + vb * vb);
      }
      double lap = (U(j,i+1) - 2 * uc + U(j,i-1)) / (dx[j] * dx[j]) + ((j > 0 ? U(j-1,i) : uc) - 2 * uc + (j < ny - 1 ? U(j+1,i) : uc)) / (dy * dy);
      double un1 = uc + dt * (-G * (eR - eL) / dx[j] - adv + fc[j] * vb + nuu * lap);
      double Df = fmax(0.5 * (fmax(D(j,i-1), 0) + fmax(D(j,i), 0)), 0.1), sp = sqrt(un1 * un1 + vb * vb);
      double nf = mn ? mmul * 0.5 * (mn[(size_t)j * nx + i - 1] + mn[(size_t)j * nx + i]) : mann;
      un[q] = un1 / (1 + dt * G * nf * nf * sp / pow(Df, 4.0 / 3.0));
    }
    /* ---- momentum: v faces (between rows j-1 and j) ---- */
    #pragma omp parallel for schedule(static)
    for (int j = 1; j < ny; j++) for (int i = 0; i < nx; i++) {
      size_t q = (size_t)j * nx + i;
      if (L(j-1,i) || L(j,i)) { vn[q] = 0; continue; }
      double eS = E(j-1,i), eN = E(j,i), bS = -H(j-1,i), bN = -H(j,i);
      if (fmax(eS, eN) < fmax(bS, bN) + DMIN) { vn[q] = 0; continue; }
      double vc = V(j,i), ub = 0.25 * (U(j-1,i) + U(j-1,i+1) + U(j,i) + U(j,i+1)), dxv = 0.5 * (dx[j-1] + dx[j]);
      double adv = 0;
      if (vc > 0) adv += vc * (vc - V(j-1,i)) / dy; else adv += vc * (V(j+1,i) - vc) / dy;
      if (ub > 0 && i > 0) adv += ub * (vc - V(j,i-1)) / dxv; else if (ub < 0 && i < nx - 1) adv += ub * (V(j,i+1) - vc) / dxv;
      double nuu = nu;
      if (A2) {
        adv = 0;
        if (vc > 0) adv += vc * (j > 1 ? up2(V(j-2,i), V(j-1,i), vc, V(j+1,i)) : vc - V(j-1,i)) / dy; else adv -= vc * (j < ny - 1 ? up2(V(j+2,i), V(j+1,i), vc, V(j-1,i)) : vc - V(j+1,i)) / dy;
        if (ub > 0 && i > 0) adv += ub * (i > 1 && i < nx - 1 ? up2(V(j,i-2), V(j,i-1), vc, V(j,i+1)) : vc - V(j,i-1)) / dxv; else if (ub < 0 && i < nx - 1) adv -= ub * (i < nx - 2 && i > 0 ? up2(V(j,i+2), V(j,i+1), vc, V(j,i-1)) : vc - V(j,i+1)) / dxv;
        double vy = 0.5 * (V(j+1,i) - V(j-1,i)) / dy, vx = (i > 0 && i < nx - 1) ? 0.5 * (V(j,i+1) - V(j,i-1)) / dxv : 0, uy = 0.5 * (U(j,i) + U(j,i+1) - U(j-1,i) - U(j-1,i+1)) / dy, ux = 0.5 * (U(j,i+1) + U(j-1,i+1) - U(j,i) - U(j-1,i)) / dxv;
        nuu += 0.0225 * dxv * dy * sqrt(2 * ux * ux + 2 * vy * vy + (uy + vx) * (uy + vx)) + 0.5 * dt * (vc * vc + ub * ub);
      }
      double lap = (V(j+1,i) - 2 * vc + V(j-1,i)) / (dy * dy) + ((i > 0 ? V(j,i-1) : vc) - 2 * vc + (i < nx - 1 ? V(j,i+1) : vc)) / (dxv * dxv);
      double vn1 = vc + dt * (-G * (eN - eS) / dy - adv - 0.5 * (fc[j-1] + fc[j]) * ub + nuu * lap);
      double Df = fmax(0.5 * (fmax(D(j-1,i), 0) + fmax(D(j,i), 0)), 0.1), sp = sqrt(vn1 * vn1 + ub * ub);
      double nf = mn ? mmul * 0.5 * (mn[(size_t)(j - 1) * nx + i] + mn[(size_t)j * nx + i]) : mann;
      vn[q] = vn1 / (1 + dt * G * nf * nf * sp / pow(Df, 4.0 / 3.0));
    }
    /* open edges: zero-gradient normal velocity; north edge closed */
    for (int j = 0; j < ny; j++) { un[(size_t)j * (nx + 1)] = L(j,0) ? 0 : un[(size_t)j * (nx + 1) + 1]; un[(size_t)j * (nx + 1) + nx] = L(j,nx-1) ? 0 : un[(size_t)j * (nx + 1) + nx - 1]; }
    for (int i = 0; i < nx; i++) { vn[i] = L(0,i) ? 0 : vn[nx + i]; vn[(size_t)ny * nx + i] = (NO && !L(ny-1,i)) ? vn[(size_t)(ny - 1) * nx + i] : 0; }
    double *tp = u; u = un; un = tp; tp = v; v = vn; vn = tp;
    /* ---- continuity with upwind face depths ---- */
    #pragma omp parallel for schedule(static)
    for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++) {
      if (L(j,i)) continue;
      double uw = U(j,i), ue = U(j,i+1), vs = V(j,i), vnn = V(j+1,i);
      double Dw = uw > 0 ? (i > 0 ? fmax(D(j,i-1), 0) : fmax(D(j,i), 0)) : fmax(D(j,i), 0);
      double De = ue > 0 ? fmax(D(j,i), 0) : (i < nx - 1 ? fmax(D(j,i+1), 0) : fmax(D(j,i), 0));
      double Ds = vs > 0 ? (j > 0 ? fmax(D(j-1,i), 0) : fmax(D(j,i), 0)) : fmax(D(j,i), 0);
      double Dn = vnn > 0 ? fmax(D(j,i), 0) : (j < ny - 1 ? fmax(D(j+1,i), 0) : fmax(D(j,i), 0));
      double div = (ue * De - uw * Dw) / dx[j] + (vnn * Dn * csv[j + 1] - vs * Ds * csv[j]) / (dy * cs[j]);
      un[(size_t)j * (nx + 1) + i] = -div;   /* reuse un as scratch for d(eta)/dt */
    }
    #pragma omp parallel for schedule(static)
    for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++) {
      if (L(j,i)) continue;
      double e = E(j,i) + dt * un[(size_t)j * (nx + 1) + i];
      E(j,i) = fmax(e, -H(j,i));
    }
    /* ---- boundary nudging towards Copernicus (linear in time) ---- */
    double ramp = fmin(1.0, t / 10800.0);   /* currents nudged in over 3 h */
    for (int b = 0; b < nb; b++) {
      int j = bc[2 * b], i = bc[2 * b + 1]; if (L(j,i)) continue;
      double tb = (t + toff + bo[b]) / bdt; int k0 = (int)tb; if (k0 >= nt - 1) k0 = nt - 2; if (k0 < 0) k0 = 0; double a = tb - k0; if (a > 1) a = 1; if (a < 0) a = 0;
      double ee = (1 - a) * bd[((size_t)k0 * 3 + 0) * nb + b] + a * bd[((size_t)(k0 + 1) * 3 + 0) * nb + b];
      double ue = (1 - a) * bd[((size_t)k0 * 3 + 1) * nb + b] + a * bd[((size_t)(k0 + 1) * 3 + 1) * nb + b];
      double ve = (1 - a) * bd[((size_t)k0 * 3 + 2) * nb + b] + a * bd[((size_t)(k0 + 1) * 3 + 2) * nb + b];
      double w = bw[b] * fmin(1.0, dt / 30.0);   /* full strength at the edge relaxes over about 30 s */
      E(j,i) = fmax(E(j,i) + w * (ee - E(j,i)), -H(j,i));
      if (D(j,i) > DMIN) { U(j,i) += w * (ramp * ue - U(j,i)); V(j,i) += w * (ramp * ve - V(j,i)); }
    }
    if (np_ && t + 1e-6 >= nextpt) {
      for (int p = 0; p < np_; p++) { int j = pts[2 * p], i = pts[2 * p + 1]; float o[3] = {(float)E(j,i), (float)(0.5 * (U(j,i) + U(j,i+1))), (float)(0.5 * (V(j,i) + V(j+1,i)))}; fwrite(o, 4, 3, fpo); }
      nextpt += 300;
    }
    /* ---- output ---- */
    if (t + 1e-6 >= nextout) {
      for (int j = 0; j < ny; j++) for (int i = 0; i < nx; i++) {
        size_t k = (size_t)j * nx + i; int wet = !L(j,i) && D(j,i) > 0.05;
        double uc = 0.5 * (U(j,i) + U(j,i+1)), vc = 0.5 * (V(j,i) + V(j+1,i));
        frame[k * 3] = (short)fmax(-32000, fmin(32000, E(j,i) * 1000));
        frame[k * 3 + 1] = wet ? (short)fmax(-32000, fmin(32000, uc * 1000)) : -32768;
        frame[k * 3 + 2] = wet ? (short)fmax(-32000, fmin(32000, vc * 1000)) : -32768;
      }
      fwrite(frame, 2, N * 3, fo); fflush(fo); nout++; nextout += outdt;
    }
    if (s % 36000 == 0) {
      double mx = 0; for (int j = 0; j < ny; j++) for (int i = 1; i < nx; i++) mx = fmax(mx, fabs(U(j,i)));
      if (!isfinite(mx)) { fprintf(stderr, "blew up at t=%.0f\n", t); return 2; }
      fprintf(stderr, "t=%6.2f h  max|u|=%.2f m/s  frames=%d\n", t / 3600, mx, nout);
    }
  }
  fclose(fo); if (fpo) fclose(fpo); fprintf(stderr, "done, %d frames\n", nout); return 0;
}
