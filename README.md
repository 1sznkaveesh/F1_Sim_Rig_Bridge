# F1_Sim_Rig_Bridge

This Python program connects Assetto Corsa to a 2DOF motion simulator driven by an Arduino running SMC3 firmware. It receives real-time telemetry over UDP, extracts the vehicle's longitudinal (surge), lateral (sway) and vertical (heave) accelerations and converts them into smooth motor position commands.

The controller applies configurable motion mixing, deadband filtering to reduce noise, exponential smoothing for realistic movement, and safety limits to prevent excessive motor travel. Processed commands are transmitted over a high-speed serial connection to the SMC3 controller, allowing the motion platform to reproduce acceleration, braking, cornering, and road surface effects in real time.

2DOF motion cueing using:
    Surge (acceleration/braking)
    Sway (cornering/lateral G-forces)
    Heave (bumps and elevation changes)
