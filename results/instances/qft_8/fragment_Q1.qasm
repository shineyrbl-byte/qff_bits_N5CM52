OPENQASM 3.0;
include "stdgates.inc";
bit[8] mid;
bit[1] cut;
bit[8] out;
qubit[5] Q0_d;
qubit[2] Q0_c;
qubit[4] Q1_d;
qubit[2] Q1_c;
ry(1.6079350561067187) Q1_d[0];
ry(0.45289078026435103) Q1_d[1];
ry(0.9525146483090433) Q1_d[2];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
rz(5.971939531762716) Q1_d[0];
rz(5.960540267916768) Q1_d[1];
rz(2.8494112760217813) Q1_d[2];
h Q1_d[2];
cx Q1_d[2], Q1_c[0];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
mid[0] = measure Q1_c[0];
reset Q1_c[0];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
if (mid[1]) {
  z Q1_d[2];
}
cp(pi/64) Q1_d[1], Q1_d[2];
cp(0.024543692606170175) Q1_d[0], Q1_d[2];
rz(pi/64) Q1_d[1];
if (mid[3]) {
  x Q1_c[1];
}
if (mid[2]) {
  z Q1_c[1];
}
swap Q1_c[1], Q1_d[3];
cp(pi/64) Q1_d[0], Q1_d[3];
cx Q1_d[1], Q1_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
h Q1_d[1];
mid[5] = measure Q1_c[0];
mid[4] = measure Q1_d[1];
reset Q1_c[0];
reset Q1_d[1];
cx Q1_d[0], Q1_c[1];
mid[6] = measure Q1_c[1];
reset Q1_c[1];
if (mid[7]) {
  z Q1_d[0];
}
h Q1_d[0];
out[0] = measure Q1_d[0];
out[6] = measure Q1_d[3];
out[7] = measure Q1_d[2];
