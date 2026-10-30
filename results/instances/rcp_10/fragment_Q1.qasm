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
rx(2.818680285825393) Q1_d[0];
rx(0.016541442142122352) Q1_d[1];
h Q1_d[2];
h Q1_d[3];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
cp(pi) Q1_d[0], Q1_d[2];
cp(pi/8) Q1_d[3], Q1_d[1];
rx(1.5609739343961557) Q1_d[0];
h Q1_d[2];
h Q1_d[1];
rx(0.48525379752815695) Q1_d[3];
cp(pi/8) Q1_d[2], Q1_d[1];
rx(0.473714533268704) Q1_d[1];
h Q1_d[2];
rz(pi/16) Q1_d[1];
h Q1_d[1];
cx Q1_d[0], Q1_c[0];
h Q1_d[0];
mid[3] = measure Q1_c[0];
mid[2] = measure Q1_d[0];
reset Q1_c[0];
reset Q1_d[0];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
if (mid[4]) {
  x Q1_c[1];
}
cp(pi/4) Q1_c[1], Q1_d[3];
h Q1_c[1];
h Q1_d[3];
mid[5] = measure Q1_c[1];
cp(pi/2) Q1_d[2], Q1_d[3];
rx(1.012105887261728) Q1_d[2];
h Q1_d[3];
reset Q1_c[1];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
if (mid[9]) {
  x Q1_c[0];
}
if (mid[8]) {
  z Q1_c[0];
}
swap Q1_c[0], Q1_d[0];
cx Q1_d[1], Q1_c[1];
h Q1_d[1];
mid[11] = measure Q1_c[1];
mid[10] = measure Q1_d[1];
cp(pi/2) Q1_d[3], Q1_d[0];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
rx(0.016269886799688934) Q1_d[0];
rx(2.2803232072157034) Q1_d[3];
reset Q1_c[1];
reset Q1_d[1];
h Q1_c[1];
cx Q1_c[1], Q2_c[1];
cx Q1_d[2], Q1_c[0];
mid[12] = measure Q1_c[0];
reset Q1_c[0];
cx Q1_d[3], Q1_c[1];
h Q1_d[3];
mid[17] = measure Q1_c[1];
mid[16] = measure Q1_d[3];
reset Q1_c[1];
reset Q1_d[3];
h Q0_c[0];
cx Q0_c[0], Q1_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
if (mid[13]) {
  z Q1_d[2];
}
rx(0.04483426467115912) Q1_d[2];
if (mid[18]) {
  x Q1_c[0];
}
cp(pi/4) Q1_c[0], Q1_d[2];
if (mid[20]) {
  x Q1_c[1];
}
cp(pi) Q1_c[1], Q1_d[0];
h Q1_c[0];
h Q1_d[2];
mid[19] = measure Q1_c[0];
h Q1_c[1];
rx(1.2932245204260033) Q1_d[0];
mid[22] = measure Q1_c[1];
cp(pi) Q1_d[2], Q1_d[0];
reset Q1_c[0];
reset Q1_c[1];
out[1] = measure Q1_d[0];
out[5] = measure Q1_d[2];
