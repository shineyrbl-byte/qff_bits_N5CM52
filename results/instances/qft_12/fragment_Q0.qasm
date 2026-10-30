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
ry(1.8852714037890694) Q0_d[0];
ry(0.5903086316901581) Q0_d[1];
ry(0.8638417461758383) Q0_d[2];
ry(1.7664096755567886) Q0_d[3];
ry(2.799816933697117) Q0_d[4];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
rz(4.577680797454887) Q0_d[0];
rz(0.3464964785996422) Q0_d[1];
rz(4.130773459521102) Q0_d[2];
rz(0.9428690079622023) Q0_d[3];
rz(4.873011968122676) Q0_d[4];
h Q0_d[4];
cx Q0_d[4], Q0_c[0];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
mid[0] = measure Q0_c[0];
cp(pi/64) Q0_d[3], Q0_d[4];
cp(0.024543692606170175) Q0_d[2], Q0_d[4];
reset Q0_c[0];
cx Q0_d[3], Q0_c[1];
mid[2] = measure Q0_c[1];
reset Q0_c[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
if (mid[1]) {
  z Q0_d[4];
}
cp(0.012271846303085088) Q0_d[1], Q0_d[4];
cp(0.006135923151542766) Q0_d[0], Q0_d[4];
if (mid[3]) {
  z Q0_d[3];
}
cx Q0_d[3], Q0_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
h Q0_d[3];
mid[5] = measure Q0_c[0];
mid[4] = measure Q0_d[3];
reset Q0_c[0];
reset Q0_d[3];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
if (mid[7]) {
  x Q0_c[1];
}
if (mid[6]) {
  z Q0_c[1];
}
swap Q0_c[1], Q0_d[3];
cp(pi/64) Q0_d[2], Q0_d[3];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
cp(0.024543692606170175) Q0_d[1], Q0_d[3];
cp(0.012271846303085088) Q0_d[0], Q0_d[3];
rz(0.024543692606170175) Q0_d[1];
rz(0.003067961575771383) Q0_d[3];
cx Q0_d[2], Q0_c[0];
mid[8] = measure Q0_c[0];
reset Q0_c[0];
h Q0_c[0];
cx Q0_c[0], Q2_c[1];
if (mid[9]) {
  x Q0_c[1];
}
cp(0.003067961575771161) Q0_c[1], Q0_d[4];
h Q0_c[1];
mid[11] = measure Q0_c[1];
if (mid[10]) {
  z Q0_d[2];
}
reset Q0_c[1];
cx Q0_d[0], Q0_c[0];
h Q0_d[0];
mid[13] = measure Q0_c[0];
mid[12] = measure Q0_d[0];
reset Q0_c[0];
reset Q0_d[0];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
cx Q0_d[1], Q0_c[0];
h Q0_d[1];
mid[19] = measure Q0_c[0];
mid[18] = measure Q0_d[1];
reset Q0_c[0];
reset Q0_d[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
cx Q0_d[2], Q0_c[0];
h Q0_d[2];
mid[21] = measure Q0_c[0];
mid[20] = measure Q0_d[2];
reset Q0_c[0];
reset Q0_d[2];
if (mid[22]) {
  x Q0_c[1];
}
cp(0.0015339807878858025) Q0_c[1], Q0_d[4];
cp(0.003067961575771161) Q0_c[1], Q0_d[3];
h Q0_c[1];
mid[25] = measure Q0_c[1];
reset Q0_c[1];
out[10] = measure Q0_d[3];
out[11] = measure Q0_d[4];
