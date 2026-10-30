| instance | QPUs / network | stage | cost | e-bits | e-bits/2q | messages | makespan (us) | cuts | O_sampling | migrations | peak comm | valid | verified |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qft_8 | net_2x5_all | baseline | 21.38 | 15 | 0.54 | 30 | 67.6 | 0 | 0.00 | 0 | 2 | True | pass |
| qft_8 | net_2x5_all | static+packing | 12.94 | 9 | 0.32 | 18 | 42.7 | 0 | 0.00 | 0 | 2 | True | - |
| qft_8 | net_2x5_all | time-sliced+packing | 11.21 | 8 | 0.29 | 12 | 40.2 | 0 | 0.00 | 4 | 2 | True | - |
| qft_8 | net_2x5_all | optimised | 5.98 | 4 | 0.14 | 6 | 23.4 | 1 | 0.21 | 2 | 2 | True | pass |
