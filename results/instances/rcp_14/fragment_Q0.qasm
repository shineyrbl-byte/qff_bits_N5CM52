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
h Q0_d[0];
h Q0_d[1];
h Q0_c[0];
cx Q0_c[0], Q3_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
cx Q0_d[0], Q0_c[0];
mid[0] = measure Q0_c[0];
reset Q0_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
if (mid[2]) {
  x Q0_c[1];
}
cp(pi/8) Q0_c[1], Q0_d[1];
h Q0_c[1];
h Q0_d[1];
mid[6] = measure Q0_c[1];
reset Q0_c[1];
if (mid[4]) {
  z Q0_d[0];
}
rx(0.37314929398614044) Q0_d[0];
cp(pi/4) Q0_d[0], Q0_d[1];
h Q0_d[0];
h Q0_d[1];
h Q3_c[1];
cx Q3_c[1], Q0_c[1];
if (mid[9]) {
  x Q0_c[0];
}
if (mid[8]) {
  z Q0_c[0];
}
swap Q0_c[0], Q0_d[2];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
if (mid[14]) {
  x Q0_c[1];
}
cp(pi/4) Q0_c[1], Q0_d[1];
h Q0_c[1];
h Q0_d[1];
mid[15] = measure Q0_c[1];
reset Q0_c[1];
h Q0_c[1];
cx Q0_c[1], Q3_c[0];
if (mid[17]) {
  x Q0_c[0];
}
if (mid[16]) {
  z Q0_c[0];
}
if (mid[18]) {
  x Q0_c[0];
}
cp(pi/4) Q0_c[0], Q0_d[0];
h Q0_c[0];
rx(2.741095505151749) Q0_d[0];
mid[21] = measure Q0_c[0];
cp(pi) Q0_d[1], Q0_d[0];
rx(0.9624082623745229) Q0_d[0];
rx(1.5453777809357307) Q0_d[1];
reset Q0_c[0];
cx Q0_d[2], Q0_c[1];
mid[20] = measure Q0_c[1];
reset Q0_c[1];
if (mid[23]) {
  z Q0_d[2];
}
rx(2.2747945185971443) Q0_d[2];
h Q1_c[1];
cx Q1_c[1], Q0_c[0];
h Q0_c[1];
cx Q0_c[1], Q3_c[0];
cx Q0_c[0], Q0_c[1];
h Q0_c[0];
mid[28] = measure Q0_c[1];
mid[27] = measure Q0_c[0];
reset Q0_c[1];
reset Q0_c[0];
h Q1_c[0];
cx Q1_c[0], Q0_c[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
if (mid[30]) {
  x Q0_c[1];
}
cp(pi/4) Q0_c[1], Q0_d[2];
h Q0_c[1];
rx(2.1856333797249037) Q0_d[2];
mid[33] = measure Q0_c[1];
cp(pi/8) Q0_d[0], Q0_d[2];
rx(0.18710855317104205) Q0_d[0];
rx(1.109934002858463) Q0_d[2];
reset Q0_c[1];
cx Q0_d[1], Q0_c[0];
h Q0_d[1];
mid[35] = measure Q0_c[0];
mid[34] = measure Q0_d[1];
reset Q0_c[0];
reset Q0_d[1];
h Q0_c[0];
cx Q0_c[0], Q1_c[1];
h Q0_c[1];
cx Q0_c[1], Q3_c[1];
cx Q0_d[0], Q0_c[0];
cx Q0_d[2], Q0_c[1];
mid[38] = measure Q0_c[0];
mid[42] = measure Q0_c[1];
reset Q0_c[0];
reset Q0_c[1];
if (mid[43]) {
  z Q0_d[0];
}
if (mid[45]) {
  z Q0_d[2];
}
out[5] = measure Q0_d[0];
out[12] = measure Q0_d[2];
