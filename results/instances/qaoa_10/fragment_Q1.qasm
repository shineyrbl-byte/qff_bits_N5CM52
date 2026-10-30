OPENQASM 3.0;
include "stdgates.inc";
bit[20] mid;
bit[1] cut;
bit[10] out;
qubit[4] Q0_d;
qubit[2] Q0_c;
qubit[2] Q1_d;
qubit[2] Q1_c;
qubit[4] Q2_d;
qubit[2] Q2_c;
h Q1_d[0];
h Q1_d[1];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
rz(2.0100058474907603) Q1_d[0];
rz(2.0100058474907603) Q1_d[1];
cx Q1_d[0], Q1_c[0];
mid[0] = measure Q1_c[0];
rz(2.0100058474907603) Q1_d[0];
rz(2.0100058474907603) Q1_d[0];
cp(2.2631736121980657) Q1_d[0], Q1_d[1];
rz(2.0100058474907603) Q1_d[1];
reset Q1_c[0];
h Q1_c[0];
cx Q1_c[0], Q0_c[0];
h Q1_c[1];
cx Q1_c[1], Q2_c[0];
if (mid[3]) {
  z Q1_d[0];
}
rx(2.0158815794729876) Q1_d[0];
rz(1.4306511220842841) Q1_d[0];
cx Q1_d[0], Q1_c[0];
cx Q1_d[1], Q1_c[1];
mid[6] = measure Q1_c[0];
rz(1.4306511220842841) Q1_d[0];
mid[7] = measure Q1_c[1];
rz(2.0100058474907603) Q1_d[1];
reset Q1_c[0];
reset Q1_c[1];
if (mid[8]) {
  z Q1_d[1];
}
rx(2.0158815794729876) Q1_d[1];
rz(1.4306511220842841) Q1_d[1];
if (mid[14]) {
  z Q1_d[0];
}
rz(1.4306511220842841) Q1_d[0];
cp(-2.8613022441685683) Q1_d[0], Q1_d[1];
rx(0.9716027601762832) Q1_d[0];
rz(1.4306511220842841) Q1_d[1];
h Q1_c[0];
cx Q1_c[0], Q2_c[1];
cx Q1_d[1], Q1_c[0];
mid[17] = measure Q1_c[0];
rz(1.4306511220842841) Q1_d[1];
reset Q1_c[0];
if (mid[18]) {
  z Q1_d[1];
}
rx(0.9716027601762832) Q1_d[1];
out[1] = measure Q1_d[0];
out[9] = measure Q1_d[1];
