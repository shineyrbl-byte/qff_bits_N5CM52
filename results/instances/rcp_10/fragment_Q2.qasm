OPENQASM 3.0;
include "stdgates.inc";
bit[24] mid;
bit[1] cut;
bit[10] out;
qubit[4] Q0_d;
qubit[2] Q0_c;
qubit[4] Q1_d;
qubit[2] Q1_c;
qubit[4] Q2_d;
qubit[2] Q2_c;
rx(0.7075092536100441) Q2_d[0];
h Q2_d[1];
h Q2_d[2];
h Q2_c[0];
cx Q2_c[0], Q0_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
cp(pi/8) Q2_d[2], Q2_d[0];
h Q2_d[0];
h Q2_d[2];
cx Q2_d[1], Q2_c[0];
mid[0] = measure Q2_c[0];
reset Q2_c[0];
if (mid[3]) {
  x Q2_c[1];
}
if (mid[2]) {
  z Q2_c[1];
}
swap Q2_c[1], Q2_d[3];
cp(pi) Q2_d[2], Q2_d[3];
rx(1.1920653049752339) Q2_d[3];
rx(0.6754551042493782) Q2_d[2];
h Q0_c[0];
cx Q0_c[0], Q2_c[0];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
if (mid[1]) {
  z Q2_d[1];
}
h Q2_d[1];
cp(pi) Q2_d[0], Q2_d[1];
rx(1.8535135684411377) Q2_d[0];
h Q2_d[1];
rz(pi/16) Q2_d[0];
cp(pi) Q2_d[2], Q2_d[1];
rx(0.07915830420426151) Q2_d[1];
h Q2_d[2];
h Q2_d[0];
cx Q2_d[0], Q2_c[1];
h Q2_d[0];
mid[9] = measure Q2_c[1];
mid[8] = measure Q2_d[0];
reset Q2_c[1];
reset Q2_d[0];
if (mid[6]) {
  x Q2_c[0];
}
cp(pi) Q2_c[0], Q2_d[3];
rx(1.182143101620957) Q2_d[3];
h Q2_c[0];
mid[7] = measure Q2_c[0];
cp(pi/8) Q2_d[1], Q2_d[3];
h Q2_d[3];
rx(2.491357298403688) Q2_d[1];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
h Q1_c[1];
cx Q1_c[1], Q2_c[1];
cx Q2_d[2], Q2_c[0];
mid[14] = measure Q2_c[0];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
if (mid[17]) {
  x Q2_c[1];
}
if (mid[16]) {
  z Q2_c[1];
}
swap Q2_c[1], Q2_d[0];
h Q2_c[1];
cx Q2_c[1], Q0_c[1];
if (mid[15]) {
  z Q2_d[2];
}
h Q2_d[2];
cp(pi/8) Q2_d[0], Q2_d[2];
rx(1.978016424147953) Q2_d[0];
rx(1.0451496282438306) Q2_d[2];
cx Q2_d[3], Q2_c[0];
mid[20] = measure Q2_c[0];
reset Q2_c[0];
cx Q2_d[1], Q2_c[1];
mid[21] = measure Q2_c[1];
reset Q2_c[1];
if (mid[22]) {
  z Q2_d[3];
}
rx(1.3403589469097195) Q2_d[3];
cp(pi) Q2_d[3], Q2_d[0];
if (mid[23]) {
  z Q2_d[1];
}
rx(2.125196952280653) Q2_d[1];
cp(pi/4) Q2_d[2], Q2_d[1];
out[0] = measure Q2_d[3];
out[6] = measure Q2_d[1];
out[7] = measure Q2_d[0];
out[8] = measure Q2_d[2];
