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
rx(1.0012596288055424) Q3_d[0];
rx(2.73286049052822) Q3_d[1];
h Q3_d[2];
h Q3_d[3];
h Q0_c[0];
cx Q0_c[0], Q3_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[1];
cp(pi) Q3_d[1], Q3_d[0];
h Q3_d[0];
rx(2.723838959983783) Q3_d[1];
cx Q3_d[3], Q3_c[1];
mid[3] = measure Q3_c[1];
reset Q3_c[1];
h Q3_c[1];
cx Q3_c[1], Q2_c[0];
if (mid[0]) {
  x Q3_c[0];
}
cp(pi/8) Q3_c[0], Q3_d[2];
rx(2.262265347296139) Q3_d[2];
h Q3_c[0];
mid[4] = measure Q3_c[0];
cp(pi/4) Q3_d[1], Q3_d[2];
h Q3_d[1];
rx(2.3234438475132158) Q3_d[2];
reset Q3_c[0];
if (mid[7]) {
  z Q3_d[3];
}
rx(0.7596998933271809) Q3_d[3];
cp(pi/8) Q3_d[3], Q3_d[0];
h Q3_d[0];
h Q3_d[3];
cx Q3_d[2], Q3_c[1];
h Q2_c[1];
cx Q2_c[1], Q3_c[0];
h Q3_d[2];
mid[11] = measure Q3_c[1];
mid[10] = measure Q3_d[2];
reset Q3_c[1];
reset Q3_d[2];
h Q3_c[1];
cx Q3_c[1], Q0_c[1];
cx Q3_d[1], Q3_c[1];
mid[14] = measure Q3_c[1];
if (mid[13]) {
  x Q3_c[0];
}
if (mid[12]) {
  z Q3_c[0];
}
swap Q3_c[0], Q3_d[2];
reset Q3_c[1];
cp(pi/2) Q3_d[2], Q3_d[3];
h Q3_d[2];
rx(2.3338752419994964) Q3_d[3];
cp(pi/8) Q3_d[2], Q3_d[3];
h Q3_d[2];
h Q3_d[3];
h Q0_c[1];
cx Q0_c[1], Q3_c[0];
if (mid[15]) {
  z Q3_d[1];
}
rx(1.9170386639881072) Q3_d[1];
if (mid[20]) {
  x Q3_c[0];
}
cp(pi) Q3_c[0], Q3_d[0];
rx(2.2441961796687386) Q3_d[0];
h Q3_c[0];
mid[23] = measure Q3_c[0];
h Q3_c[1];
cx Q3_c[1], Q2_c[0];
reset Q3_c[0];
h Q0_c[1];
cx Q0_c[1], Q3_c[0];
cx Q3_d[1], Q3_c[1];
mid[26] = measure Q3_c[1];
reset Q3_c[1];
if (mid[31]) {
  z Q3_d[1];
}
h Q3_d[1];
if (mid[28]) {
  x Q3_c[0];
}
cp(pi/2) Q3_d[1], Q3_d[3];
if (mid[27]) {
  z Q3_c[0];
}
if (mid[29]) {
  x Q3_c[0];
}
cp(pi/4) Q3_c[0], Q3_d[0];
rx(2.218524153083662) Q3_d[1];
rx(3.019009588190246) Q3_d[3];
rz(pi/16) Q3_d[3];
rx(2.2136690303555593) Q3_d[0];
h Q3_c[0];
mid[32] = measure Q3_c[0];
cp(pi) Q3_d[0], Q3_d[2];
rx(1.5620981856454845) Q3_d[0];
rx(2.261103358679549) Q3_d[2];
reset Q3_c[0];
h Q3_c[0];
cx Q3_c[0], Q2_c[1];
cx Q3_d[0], Q3_c[0];
mid[39] = measure Q3_c[0];
reset Q3_c[0];
h Q2_c[0];
cx Q2_c[0], Q3_c[0];
h Q0_c[1];
cx Q0_c[1], Q3_c[1];
if (mid[44]) {
  z Q3_d[0];
}
if (mid[40]) {
  x Q3_c[0];
}
if (mid[42]) {
  x Q3_c[1];
}
cp(pi/4) Q3_c[0], Q3_d[2];
cp(pi/8) Q3_c[1], Q3_d[1];
h Q3_c[0];
h Q3_c[1];
mid[41] = measure Q3_c[0];
mid[45] = measure Q3_c[1];
reset Q3_c[0];
reset Q3_c[1];
out[1] = measure Q3_d[0];
out[2] = measure Q3_d[1];
out[8] = measure Q3_d[2];
out[13] = measure Q3_d[3];
