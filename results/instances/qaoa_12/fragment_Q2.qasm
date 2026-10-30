OPENQASM 3.0;
include "stdgates.inc";
bit[30] mid;
bit[1] cut;
bit[12] out;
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
cx Q2_c[0], Q3_c[0];
rz(1.4763287029438863) Q2_d[0];
rz(1.4763287029438863) Q2_d[1];
rz(1.4763287029438863) Q2_d[2];
rz(1.4763287029438863) Q2_d[3];
cx Q2_d[0], Q2_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[1];
mid[0] = measure Q2_c[0];
rz(1.4763287029438863) Q2_d[0];
rz(1.4763287029438863) Q2_d[0];
cp(-2.9526574058877726) Q2_d[0], Q2_d[2];
rz(1.4763287029438863) Q2_d[2];
reset Q2_c[0];
h Q3_c[0];
cx Q3_c[0], Q2_c[0];
if (mid[8]) {
  z Q2_d[0];
}
rx(1.0865417396266768) Q2_d[0];
rz(1.1381344795907564) Q2_d[0];
if (mid[1]) {
  x Q2_c[1];
}
cp(-2.9526574058877726) Q2_c[1], Q2_d[1];
h Q2_c[1];
rz(1.4763287029438863) Q2_d[1];
mid[2] = measure Q2_c[1];
reset Q2_c[1];
h Q2_c[1];
cx Q2_c[1], Q1_c[0];
cx Q2_c[0], Q2_c[1];
h Q2_c[0];
mid[4] = measure Q2_c[1];
mid[3] = measure Q2_c[0];
reset Q2_c[1];
reset Q2_c[0];
h Q2_c[1];
cx Q2_c[1], Q1_c[1];
h Q2_c[0];
cx Q2_c[0], Q3_c[0];
cx Q2_d[1], Q2_c[1];
cx Q2_d[3], Q2_c[0];
mid[7] = measure Q2_c[1];
rz(1.4763287029438863) Q2_d[1];
mid[9] = measure Q2_c[0];
rz(1.4763287029438863) Q2_d[3];
cp(-2.9526574058877726) Q2_d[1], Q2_d[2];
rz(1.4763287029438863) Q2_d[2];
reset Q2_c[1];
reset Q2_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
h Q3_c[1];
cx Q3_c[1], Q2_c[0];
if (mid[10]) {
  z Q2_d[1];
}
rx(1.0865417396266768) Q2_d[1];
rz(1.1381344795907564) Q2_d[1];
if (mid[14]) {
  z Q2_d[3];
}
rz(1.4763287029438863) Q2_d[3];
if (mid[11]) {
  x Q2_c[1];
}
cp(-2.9526574058877726) Q2_c[1], Q2_d[2];
if (mid[13]) {
  x Q2_c[0];
}
cp(-2.276268959181513) Q2_c[0], Q2_d[1];
rx(1.0865417396266768) Q2_d[2];
h Q2_c[1];
mid[12] = measure Q2_c[1];
rz(1.1381344795907564) Q2_d[2];
rz(1.1381344795907564) Q2_d[1];
h Q2_c[0];
mid[16] = measure Q2_c[0];
reset Q2_c[1];
reset Q2_c[0];
h Q2_c[1];
cx Q2_c[1], Q3_c[0];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
cx Q2_d[0], Q2_c[1];
mid[15] = measure Q2_c[1];
rz(1.1381344795907564) Q2_d[0];
rz(1.1381344795907564) Q2_d[0];
cp(-2.276268959181513) Q2_d[0], Q2_d[2];
rz(1.1381344795907564) Q2_d[2];
reset Q2_c[1];
h Q2_c[1];
cx Q2_c[1], Q3_c[1];
if (mid[17]) {
  x Q2_c[0];
}
cp(-2.9526574058877726) Q2_c[0], Q2_d[3];
h Q2_c[0];
rx(1.0865417396266768) Q2_d[3];
mid[18] = measure Q2_c[0];
rz(1.1381344795907564) Q2_d[3];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[0];
if (mid[19]) {
  z Q2_d[0];
}
rx(1.1489935311757646) Q2_d[0];
cx Q2_d[3], Q2_c[1];
mid[20] = measure Q2_c[1];
rz(1.1381344795907564) Q2_d[3];
rz(1.1381344795907564) Q2_d[3];
reset Q2_c[1];
h Q3_c[0];
cx Q3_c[0], Q2_c[1];
cx Q2_d[1], Q2_c[0];
mid[21] = measure Q2_c[0];
rz(1.1381344795907564) Q2_d[1];
cp(-2.276268959181513) Q2_d[1], Q2_d[2];
rz(1.1381344795907564) Q2_d[2];
reset Q2_c[0];
h Q2_c[0];
cx Q2_c[0], Q1_c[1];
if (mid[22]) {
  z Q2_d[1];
}
rx(1.1489935311757646) Q2_d[1];
cx Q2_c[1], Q2_c[0];
h Q2_c[1];
mid[24] = measure Q2_c[0];
mid[23] = measure Q2_c[1];
reset Q2_c[0];
reset Q2_c[1];
h Q1_c[0];
cx Q1_c[0], Q2_c[0];
if (mid[26]) {
  x Q2_c[0];
}
cp(-2.276268959181513) Q2_c[0], Q2_d[2];
rx(1.1489935311757646) Q2_d[2];
cp(-2.276268959181513) Q2_c[0], Q2_d[3];
h Q2_c[0];
if (mid[29]) {
  z Q2_d[3];
}
mid[28] = measure Q2_c[0];
rx(1.1489935311757646) Q2_d[3];
reset Q2_c[0];
out[2] = measure Q2_d[0];
out[3] = measure Q2_d[1];
out[5] = measure Q2_d[2];
out[9] = measure Q2_d[3];
