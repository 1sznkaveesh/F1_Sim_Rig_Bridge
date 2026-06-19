import socket
import struct
import serial
import time
import os

AC_IP = "127.0.0.1"
AC_PORT = 9996

SERIAL_PORT = "COM12"   
BAUDRATE = 500000

CENTER = 512
RANGE  = 300             
SMOOTH = 0.15

W_SURGE = 0.35
W_HEAVE = 0.15
W_SWAY = 0.45

LOG_INTERVAL = 20  

def f(raw, off):
    try:
        return struct.unpack_from("<f", raw, off)[0]
    except:
        return 0.0

def i(raw, off):
    try:
        return struct.unpack_from("<i", raw, off)[0]
    except:
        return 0

def parse_packet(raw):
    return {
        "speed_kmh": f(raw, 8),
        "surge": f(raw, 28),  
        "sway":  f(raw, 32),
        "heave": f(raw, 36),
        "gas":   f(raw, 56),
        "brake": f(raw, 60),
        "rpm":   f(raw, 68),
        "steer": f(raw, 72),
        "gear":  i(raw, 76),
    }

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def send_motor(cmd, value):
    value = clamp(value, 0, 1023)
    hi = (value >> 8) & 0xFF
    lo = value & 0xFF
    try:
        ser.write(bytes([ord('['), ord(cmd), hi, lo, ord(']')]))
    except serial.SerialException:
        pass 

print("--- Motion Rig Telemetry Interface ---")

# 1. Setup UDP Socket
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 0))
sock.settimeout(0.1) # Non-blocking timeout

print(f"Connecting to Assetto Corsa at {AC_IP}:{AC_PORT}...")

# Handshake loop
connected = False
while not connected:
    try:
        sock.sendto(struct.pack("<iii", 1, 1, 0), (AC_IP, AC_PORT))
        sock.sendto(struct.pack("<iii", 1, 1, 1), (AC_IP, AC_PORT))
        data, _ = sock.recvfrom(2048)
        connected = True
        print(">> Telemetry Connected!")
    except socket.timeout:
        print("Waiting for game...", end="\r")
        time.sleep(1)
    except KeyboardInterrupt:
        print("\nAborted.")
        exit()

# 2. Setup Serial
try:
    ser = serial.Serial(
        port=SERIAL_PORT,
        baudrate=BAUDRATE,
        timeout=0,
        write_timeout=0
    )
    time.sleep(2) # Wait for Arduino reset
    try:
        ser.write(b'[ena]')
        time.sleep(0.1)
    except:
        pass
    print(f">> Arduino Connected on {SERIAL_PORT}\n")
except Exception as e:
    print(f"\nCRITICAL ERROR: Could not open Serial Port {SERIAL_PORT}")
    print(f"Details: {e}")
    print("Check your cable or port name (e.g. /dev/ttyUSB0 on Linux)")
    exit()

motor1_s = 0.0
motor2_s = 0.0
loop_counter = 0

print("LIVE TELEMETRY (Ctrl+C to stop)")
print("------------------------------------------------------------")

while True:
    try:
        # 1. Receive Data (Non-blocking)
        try:
            data, _ = sock.recvfrom(2048)
        except socket.timeout:
            continue 
        
        if not data or len(data) < 76: # Basic check for packet size
            continue

        # 2. Parse
        t = parse_packet(data)

        surge_g = t["surge"] / 9.81
        sway_g  = t["sway"]  / 9.81
        heave_g = t["heave"] / 9.81

        # Small deadband to reduce jitter
        if abs(surge_g) < 0.02:
            surge_g = 0.0

        if abs(sway_g) < 0.02:
            sway_g = 0.0

        if abs(heave_g) < 0.02:
            heave_g = 0.0

        # 3. Mixer Logic
        motor1 = (surge_g*W_SURGE + heave_g*W_HEAVE + sway_g*W_SWAY)
        motor2 = (surge_g*W_SURGE + heave_g*W_HEAVE - sway_g*W_SWAY)

        # Safety Clamping (G-Forces)
        motor1 = clamp(motor1, -1.5, 1.5)
        motor2 = clamp(motor2, -1.5, 1.5)

        # Normalize (-1.0 to 1.0)
        motor1_n = motor1 / 1.5
        motor2_n = motor2 / 1.5

        # 4. Smoothing
        motor1_s += (motor1_n - motor1_s) * SMOOTH
        motor2_s += (motor2_n - motor2_s) * SMOOTH

        # 5. Map to Target (0-1023)
        m1_pos = int(CENTER + motor1_s * RANGE)
        m2_pos = int(CENTER + motor2_s * RANGE)

        # Hard Safety Limits
        m1_pos = clamp(m1_pos, 100, 923)
        m2_pos = clamp(m2_pos, 100, 923)

        # 6. Send to SMC3
        send_motor('A', m1_pos)
        send_motor('B', m2_pos)

        # 7. Print Debug (Rate Limited)
        loop_counter += 1
        if loop_counter % LOG_INTERVAL == 0:
            # Clear line and print update
            print(
                f"\rSPEED {t['speed_kmh']:5.0f} | "
                f"Gx={surge_g:+4.2f} Gz={heave_g:+4.2f} | "
                f"M1={m1_pos:4d} M2={m2_pos:4d} | "
                f"RPM {t['rpm']:4.0f}", 
                end=""
            )

        # 8. Prevent CPU Saturation
        time.sleep(0.005) 

    except KeyboardInterrupt:
        print("\n\nStopping Motors...")
        send_motor('A', CENTER)
        send_motor('B', CENTER)
        ser.close()
        sock.close()
        print("Done.")
        break

    except Exception as e:
        print(f"\nError in loop: {e}")