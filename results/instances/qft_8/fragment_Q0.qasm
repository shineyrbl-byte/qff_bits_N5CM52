OPENQASM 3.0;
include "stdgates.inc";
bit[8] mid;
bit[1] cut;
bit[8] out;
qubit[5] Q0_d;
qubit[2] Q0_c;
qubit[4] Q1_d;
qubit[2] Q1_c;
ry(0.9796473987943792) Q0_d[0];
ry(2.6003043881035164) Q0_d[1];
ry(1.726599491653007) Q0_d[2];
ry(2.3672312465963796) Q0_d[3];
ry(1.0358827382091003) Q0_d[4];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
rz(2.659838524324996) Q0_d[0];
rz(2.57107400134529) Q0_d[1];
rz(0.17315901540774553) Q0_d[2];
rz(3.381254158776311) Q0_d[3];
rz(4.953843645140002) Q0_d[4];
h Q0_c[1];
cx Q0_c[1], Q1_c[1];
if (mid[0]) {
  x Q0_c[0];
}
cp(pi/2) Q0_c[0], Q0_d[4];
cp(pi/4) Q0_c[0], Q0_d[3];
h Q0_d[4];
cp(pi/8) Q0_c[0], Q0_d[2];
cp(pi/2) Q0_d[3], Q0_d[4];
cp(pi/16) Q0_c[0], Q0_d[1];
cp(pi/4) Q0_d[2], Q0_d[4];
h Q0_d[3];
cp(pi/32) Q0_c[0], Q0_d[0];
cp(pi/8) Q0_d[1], Q0_d[4];
cp(pi/2) Q0_d[2], Q0_d[3];
h Q0_c[0];
cp(pi/16) Q0_d[0], Q0_d[4];
cp(pi/4) Q0_d[1], Q0_d[3];
h Q0_d[2];
mid[1] = measure Q0_c[0];
rz(pi/64) Q0_d[4];
cp(pi/8) Q0_d[0], Q0_d[3];
cp(pi/2) Q0_d[1], Q0_d[2];
cp(pi/4) Q0_d[0], Q0_d[2];
h Q0_d[1];
cp(pi/2) Q0_d[0], Q0_d[1];
reset Q0_c[0];
h Q0_d[0];
cx Q0_d[4], Q0_c[1];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
h Q0_d[4];
mid[3] = measure Q0_c[1];
mid[2] = measure Q0_d[4];
reset Q0_c[1];
reset Q0_d[4];
h Q1_c[1];
cx Q1_c[1], Q0_c[1];
if (mid[5]) {
  x Q0_c[0];
}
if (mid[4]) {
  z Q0_c[0];
}
swap Q0_c[0], Q0_d[4];
cp(pi/16) Q0_d[4], Q0_d[3];
cp(pi/8) Q0_d[4], Q0_d[2];
cp(pi/4) Q0_d[4], Q0_d[1];
cp(pi/2) Q0_d[4], Q0_d[0];
h Q0_d[4];
if (mid[6]) {
  x Q0_c[1];
}
cp(pi/32) Q0_c[1], Q0_d[3];
cp(pi/16) Q0_c[1], Q0_d[2];
cp(pi/8) Q0_c[1], Q0_d[1];
cp(pi/4) Q0_c[1], Q0_d[0];
cp(pi/2) Q0_c[1], Q0_d[4];
h Q0_c[1];
mid[7] = measure Q0_c[1];
reset Q0_c[1];
out[1] = measure Q0_d[4];
out[2] = measure Q0_d[0];
out[3] = measure Q0_d[1];
out[4] = measure Q0_d[2];
out[5] = measure Q0_d[3];
