OPENQASM 3.0;
include "stdgates.inc";
bit[44] mid;
bit[2] cut;
bit[12] out;
qubit[5] Q0_d;
qubit[2] Q0_c;
qubit[5] Q1_d;
qubit[2] Q1_c;
qubit[5] Q2_d;
qubit[2] Q2_c;
ry(1.359149714109062) Q1_d[0];
ry(1.3282172235957945) Q1_d[1];
ry(3.0392896811727788) Q1_d[2];
ry(1.2303256985675393) Q1_d[3];
ry(1.086867485391192) Q1_d[4];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
rz(4.2053189525384145) Q1_d[0];
rz(3.978414914254461) Q1_d[1];
rz(4.291822855387072) Q1_d[2];
rz(1.1765425947969412) Q1_d[3];
rz(3.2111222161317974) Q1_d[4];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
if (mid[0]) {
  x Q1_c[0];
}
cp(pi/2) Q1_c[0], Q1_d[4];
cp(pi/4) Q1_c[0], Q1_d[3];
h Q1_d[4];
cp(pi/8) Q1_c[0], Q1_d[2];
cp(pi/2) Q1_d[3], Q1_d[4];
cp(pi/16) Q1_c[0], Q1_d[1];
cp(pi/4) Q1_d[2], Q1_d[4];
h Q1_d[3];
cp(pi/32) Q1_c[0], Q1_d[0];
cp(pi/8) Q1_d[1], Q1_d[4];
cp(pi/2) Q1_d[2], Q1_d[3];
cp(pi/16) Q1_d[0], Q1_d[4];
cp(pi/4) Q1_d[1], Q1_d[3];
h Q1_d[2];
h Q1_c[0];
mid[1] = measure Q1_c[0];
cp(pi/8) Q1_d[0], Q1_d[3];
cp(pi/2) Q1_d[1], Q1_d[2];
cp(pi/4) Q1_d[0], Q1_d[2];
h Q1_d[1];
cp(pi/2) Q1_d[0], Q1_d[1];
reset Q1_c[0];
h Q1_d[0];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
if (mid[2]) {
  x Q1_c[1];
}
cp(pi/32) Q1_c[1], Q1_d[4];
h Q1_c[1];
mid[3] = measure Q1_c[1];
reset Q1_c[1];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
if (mid[5]) {
  x Q1_c[0];
}
if (mid[4]) {
  z Q1_c[0];
}
cx Q1_d[4], Q1_c[1];
h Q1_d[4];
mid[7] = measure Q1_c[1];
mid[6] = measure Q1_d[4];
reset Q1_c[1];
reset Q1_d[4];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
swap Q1_c[0], Q1_d[4];
cp(pi/16) Q1_d[4], Q1_d[3];
cp(pi/8) Q1_d[4], Q1_d[2];
cp(pi/4) Q1_d[4], Q1_d[1];
cp(pi/2) Q1_d[4], Q1_d[0];
h Q1_d[4];
if (mid[8]) {
  x Q1_c[1];
}
cp(pi/32) Q1_c[1], Q1_d[3];
rz(0.024543692606170175) Q1_d[3];
cp(pi/16) Q1_c[1], Q1_d[2];
h Q1_c[1];
mid[10] = measure Q1_c[1];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
reset Q1_c[1];
cx Q1_d[2], Q1_c[0];
h Q1_d[2];
mid[15] = measure Q1_c[0];
mid[14] = measure Q1_d[2];
reset Q1_c[0];
reset Q1_d[2];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
cx Q1_d[3], Q1_c[0];
h Q1_d[3];
mid[17] = measure Q1_c[0];
mid[16] = measure Q1_d[3];
reset Q1_c[0];
reset Q1_d[3];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
if (mid[19]) {
  x Q1_c[1];
}
if (mid[18]) {
  z Q1_c[1];
}
swap Q1_c[1], Q1_d[2];
h Q1_c[1];
cx Q1_c[1], Q2_c[1];
cx Q1_d[2], Q1_c[1];
mid[23] = measure Q1_c[1];
if (mid[21]) {
  x Q1_c[0];
}
if (mid[20]) {
  z Q1_c[0];
}
swap Q1_c[0], Q1_d[3];
reset Q1_c[1];
cp(pi/8) Q1_d[3], Q1_d[1];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
cp(pi/16) Q1_d[2], Q1_d[1];
cp(pi/4) Q1_d[3], Q1_d[0];
cp(pi/8) Q1_d[2], Q1_d[0];
cp(pi/2) Q1_d[3], Q1_d[4];
h Q1_d[3];
if (mid[26]) {
  z Q1_d[2];
}
cp(pi/4) Q1_d[2], Q1_d[4];
cp(pi/2) Q1_d[2], Q1_d[3];
h Q1_d[2];
h Q2_c[1];
cx Q2_c[1], Q1_c[1];
if (mid[24]) {
  x Q1_c[0];
}
cp(pi/32) Q1_c[0], Q1_d[1];
h Q1_c[0];
mid[27] = measure Q1_c[0];
reset Q1_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
if (mid[29]) {
  x Q1_c[1];
}
if (mid[28]) {
  z Q1_c[1];
}
cx Q1_d[0], Q1_c[0];
h Q1_d[0];
mid[31] = measure Q1_c[0];
mid[30] = measure Q1_d[0];
reset Q1_c[0];
reset Q1_d[0];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
swap Q1_c[1], Q1_d[0];
cp(pi/64) Q1_d[0], Q1_d[1];
h Q1_c[1];
cx Q1_c[1], Q2_c[0];
if (mid[32]) {
  x Q1_c[0];
}
cp(0.024543692606170175) Q1_c[0], Q1_d[1];
h Q1_c[0];
mid[34] = measure Q1_c[0];
reset Q1_c[0];
cx Q1_d[0], Q1_c[1];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
mid[33] = measure Q1_c[1];
reset Q1_c[1];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
if (mid[35]) {
  x Q1_c[0];
}
cp(pi/8) Q1_c[0], Q1_d[4];
cp(pi/16) Q1_d[0], Q1_d[4];
cp(pi/4) Q1_c[0], Q1_d[3];
h Q1_c[0];
cp(pi/8) Q1_d[0], Q1_d[3];
mid[36] = measure Q1_c[0];
if (mid[38]) {
  z Q1_d[0];
}
reset Q1_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
if (mid[37]) {
  x Q1_c[1];
}
cp(pi/32) Q1_c[1], Q1_d[4];
cp(pi/16) Q1_c[1], Q1_d[3];
cx Q1_d[2], Q1_c[0];
mid[39] = measure Q1_c[0];
cp(pi/4) Q1_d[0], Q1_d[2];
cp(pi/8) Q1_c[1], Q1_d[2];
reset Q1_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
if (mid[40]) {
  z Q1_d[2];
}
cx Q1_d[0], Q1_c[0];
mid[41] = measure Q1_c[0];
reset Q1_c[0];
if (mid[42]) {
  z Q1_d[0];
}
h Q1_d[0];
cp(pi/2) Q1_c[1], Q1_d[0];
h Q1_c[1];
mid[43] = measure Q1_c[1];
reset Q1_c[1];
out[1] = measure Q1_d[0];
out[3] = measure Q1_d[2];
out[4] = measure Q1_d[3];
out[5] = measure Q1_d[4];
out[7] = measure Q1_d[1];
