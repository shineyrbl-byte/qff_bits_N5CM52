OPENQASM 3.0;
include "stdgates.inc";
bit[46] mid;
bit[1] cut;
bit[14] out;
qubit[3] Q0_d;
qubit[2] Q0_c;
qubit[4] Q1_d;
qubit[2] Q1_c;
qubit[4] Q2_d;
qubit[2] Q2_c;
qubit[4] Q3_d;
qubit[2] Q3_c;
h Q2_d[0];
h Q2_d[1];
h Q2_d[2];
h Q2_d[3];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[1];
cp(pi/2) Q2_d[1], Q2_d[3];
rx(2.3474717388671835) Q2_d[1];
h Q2_d[3];
cx Q2_d[2], Q2_c[0];
mid[1] = measure Q2_c[0];
reset Q2_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[0];
if (mid[3]) {
  x Q2_c[1];
}
cp(pi) Q2_c[1], Q2_d[0];
h Q2_d[0];
h Q2_c[1];
mid[7] = measure Q2_c[1];
cp(pi) Q2_d[3], Q2_d[0];
h Q2_d[0];
h Q2_d[3];
reset Q2_c[1];
if (mid[5]) {
  z Q2_d[2];
}
h Q2_d[2];
cp(pi/8) Q2_d[1], Q2_d[2];
rx(3.0614442773684574) Q2_d[1];
rx(0.8062811167813354) Q2_d[2];
h Q2_c[1];
cx Q2_c[1], Q3_c[0];
if (mid[11]) {
  x Q2_c[0];
}
if (mid[10]) {
  z Q2_c[0];
}
cx Q2_d[2], Q2_c[1];
h Q2_d[2];
mid[13] = measure Q2_c[1];
mid[12] = measure Q2_d[2];
reset Q2_c[1];
reset Q2_d[2];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
swap Q2_c[0], Q2_d[2];
cp(pi/4) Q2_d[1], Q2_d[2];
h Q2_d[2];
h Q2_d[1];
cx Q2_d[0], Q2_c[1];
mid[18] = measure Q2_c[1];
reset Q2_c[1];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
if (mid[21]) {
  z Q2_d[0];
}
h Q2_d[0];
cp(pi/2) Q2_d[0], Q2_d[1];
h Q2_d[0];
rx(0.36568047461845493) Q2_d[1];
cx Q2_d[3], Q2_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
mid[19] = measure Q2_c[0];
reset Q2_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[0];
if (mid[22]) {
  z Q2_d[3];
}
h Q2_d[3];
if (mid[24]) {
  x Q2_c[1];
}
cp(pi/2) Q2_c[1], Q2_d[2];
h Q2_c[1];
h Q2_d[2];
mid[25] = measure Q2_c[1];
cp(pi/2) Q2_d[2], Q2_d[1];
h Q2_d[2];
h Q2_d[1];
reset Q2_c[1];
if (mid[26]) {
  x Q2_c[0];
}
cp(pi/8) Q2_c[0], Q2_d[3];
h Q2_c[0];
rx(0.8397223858593211) Q2_d[3];
mid[31] = measure Q2_c[0];
cp(pi/8) Q2_d[3], Q2_d[0];
rx(1.8258777331953182) Q2_d[0];
h Q2_d[3];
rz(pi/16) Q2_d[3];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
h Q3_c[0];
cx Q3_c[0], Q2_c[1];
cx Q2_d[2], Q2_c[0];
mid[36] = measure Q2_c[0];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q3_c[0];
if (mid[39]) {
  x Q2_c[1];
}
cp(pi/4) Q2_c[1], Q2_d[1];
h Q2_c[1];
mid[44] = measure Q2_c[1];
reset Q2_c[1];
if (mid[37]) {
  z Q2_d[2];
}
cx Q2_d[0], Q2_c[0];
mid[40] = measure Q2_c[0];
reset Q2_c[0];
if (mid[41]) {
  z Q2_d[0];
}
out[0] = measure Q2_d[0];
out[4] = measure Q2_d[2];
out[7] = measure Q2_d[1];
out[11] = measure Q2_d[3];
