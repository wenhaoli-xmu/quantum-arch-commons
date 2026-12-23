OPENQASM 2.0;
include "qelib1.inc";
// VQS textbook 1st-order Trotterized UCCSD for LiH (32 nearest-neighbor CX gates)
qreg q[4];
x q[0];
x q[1];
sdg q[0]; h q[0]; h q[2]; cx q[0],q[1]; cx q[1],q[2]; rz(-0.006752199474718315) q[2]; cx q[1],q[2]; cx q[0],q[1]; h q[2]; h q[0]; s q[0];
h q[0]; sdg q[2]; h q[2]; cx q[0],q[1]; cx q[1],q[2]; rz(0.006752199474718315) q[2]; cx q[1],q[2]; cx q[0],q[1]; h q[2]; s q[2]; h q[0];
sdg q[1]; h q[1]; h q[3]; cx q[1],q[2]; cx q[2],q[3]; rz(-0.006752199474718315) q[3]; cx q[2],q[3]; cx q[1],q[2]; h q[3]; h q[1]; s q[1];
h q[1]; sdg q[3]; h q[3]; cx q[1],q[2]; cx q[2],q[3]; rz(0.006752199474718315) q[3]; cx q[2],q[3]; cx q[1],q[2]; h q[3]; s q[3]; h q[1];
h q[0]; h q[1]; sdg q[2]; h q[2]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(-0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; h q[2]; s q[2]; h q[1]; h q[0];
sdg q[0]; h q[0]; sdg q[1]; h q[1]; sdg q[2]; h q[2]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; h q[2]; s q[2]; h q[1]; s q[1]; h q[0]; s q[0];
sdg q[0]; h q[0]; h q[1]; sdg q[2]; h q[2]; sdg q[3]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(-0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; s q[3]; h q[2]; s q[2]; h q[1]; h q[0]; s q[0];
h q[0]; sdg q[1]; h q[1]; sdg q[2]; h q[2]; sdg q[3]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(-0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; s q[3]; h q[2]; s q[2]; h q[1]; s q[1]; h q[0];
sdg q[0]; h q[0]; h q[1]; h q[2]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; h q[2]; h q[1]; h q[0]; s q[0];
h q[0]; sdg q[1]; h q[1]; h q[2]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; h q[2]; h q[1]; s q[1]; h q[0];
h q[0]; h q[1]; h q[2]; sdg q[3]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(-0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; s q[3]; h q[2]; h q[1]; h q[0];
sdg q[0]; h q[0]; sdg q[1]; h q[1]; h q[2]; sdg q[3]; h q[3]; cx q[0],q[1]; cx q[1],q[2]; cx q[2],q[3]; rz(0.005037339954843805) q[3]; cx q[2],q[3]; cx q[1],q[2]; cx q[0],q[1]; h q[3]; s q[3]; h q[2]; h q[1]; s q[1]; h q[0]; s q[0];
