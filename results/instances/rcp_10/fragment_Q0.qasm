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
h Q0_d[0];
rx(2.5040674617684413) Q0_d[1];
h Q0_d[2];
h Q2_c[0];
cx Q2_c[0], Q0_c[0];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
cp(pi/2) Q0_d[1], Q0_d[2];
rx(0.6302246103382594) Q0_d[1];
rx(1.6015550631502293) Q0_d[2];
cp(pi) Q0_d[1], Q0_d[2];
h Q0_d[1];
rx(0.9437975209654943) Q0_d[2];
if (mid[0]) {
  x Q0_c[0];
}
cp(pi) Q0_c[0], Q0_d[0];
h Q0_d[0];
h Q0_c[0];
mid[1] = measure Q0_c[0];
cx Q0_d[0], Q0_c[1];
mid[4] = measure Q0_c[1];
reset Q0_c[0];
reset Q0_c[1];
h Q0_c[0];
cx Q0_c[0], Q2_c[0];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
if (mid[5]) {
  z Q0_d[0];
}
rx(2.0043253712200313) Q0_d[0];
cp(pi/4) Q0_d[0], Q0_d[1];
h Q0_d[0];
rx(1.4694178130051254) Q0_d[1];
cx Q0_d[2], Q0_c[0];
mid[6] = measure Q0_c[0];
reset Q0_c[0];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
if (mid[7]) {
  z Q0_d[2];
}
h Q0_d[2];
if (mid[11]) {
  x Q0_c[1];
}
if (mid[10]) {
  z Q0_c[1];
}
swap Q0_c[1], Q0_d[3];
cp(pi/8) Q0_d[0], Q0_d[3];
h Q2_c[0];
cx Q2_c[0], Q0_c[1];
rx(2.546345135662078) Q0_d[0];
h Q0_d[3];
if (mid[12]) {
  x Q0_c[0];
}
cp(pi/2) Q0_c[0], Q0_d[1];
h Q0_c[0];
h Q0_d[1];
mid[13] = measure Q0_c[0];
reset Q0_c[0];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
if (mid[14]) {
  x Q0_c[1];
}
cp(pi/4) Q0_c[1], Q0_d[2];
h Q0_c[1];
h Q0_d[2];
mid[15] = measure Q0_c[1];
cp(pi) Q0_d[2], Q0_d[1];
rx(2.987460449257873) Q0_d[1];
h Q0_d[2];
reset Q0_c[1];
h Q2_c[1];
cx Q2_c[1], Q0_c[1];
cx Q0_d[3], Q0_c[0];
mid[18] = measure Q0_c[0];
reset Q0_c[0];
if (mid[19]) {
  z Q0_d[3];
}
h Q0_d[3];
cp(pi/8) Q0_d[1], Q0_d[3];
if (mid[21]) {
  x Q0_c[1];
}
cp(pi/8) Q0_c[1], Q0_d[0];
rx(0.21587564541487597) Q0_d[0];
h Q0_c[1];
mid[23] = measure Q0_c[1];
cp(pi/2) Q0_d[0], Q0_d[2];
reset Q0_c[1];
out[2] = measure Q0_d[0];
out[3] = measure Q0_d[3];
out[4] = measure Q0_d[1];
out[9] = measure Q0_d[2];
