import asyncio
import math
import time
from pid import PID
from mavsdk import System
from mavsdk.offboard import VelocityNedYaw
from mavsdk.telemetry import FlightMode

class SwarmUav():
    def __init__(self):
        self.__connected_drone_count = 0
        self.__drones = []
        self.__drone_positions = []
        self.__drone_yaws = []
        self.__leaderi = 0
        self.__drones_gps = []
        self.__drones_mode = []

    def get_connected_drone_count(self):
        return self.__connected_drone_count

    def get_drones(self, i):
        return self.__drones[i]

    def get_position_of_drones(self, i):
        return self.__drone_positions[i]
    
    def get_yaw_of_drones(self, i):
        return self.__drone_yaws[i]
    
    def get_leaderi(self):
        return self.__leaderi
    
    def get_drones_gps(self, i):
        return self.__drones_gps[i]
    
    def get_drones_mode(self, i):
        return self.__drones_mode[i]

    def make_leader(self, i):
        print(f"Drone {i} now leader")
        self.__leaderi = i

    def meter_to_lat(self, meter_north):
        return meter_north / 111320.0

    def meter_to_long(self, meter_east, latitude_deg):
        return meter_east / (111320.0 * math.cos(math.radians(latitude_deg)))

    def lat_to_meter(self, delta_lat_deg: float):
        return delta_lat_deg * 111320.0
    
    def long_to_meter(self, delta_lon_deg: float, latitude_deg: float):
        return delta_lon_deg * 111320.0 * math.cos(math.radians(latitude_deg))

    async def connect_drone(self, system_address, port, i):
        drone = System(port=port + i)
        await drone.connect(system_address=system_address)

        print(f"[{system_address}] Waiting for connection...")
        async for state in drone.core.connection_state():
            if state.is_connected:
                self.__connected_drone_count = self.__connected_drone_count + 1
                self.__drones.append(drone)
                print(f"[{system_address}] Drone connected!")
                break

        print(f"[{system_address}] Waiting for global position estimate...")
        async for health in drone.telemetry.health():
            if health.is_global_position_ok and health.is_home_position_ok:
                self.__drone_positions.append(0)
                self.__drone_yaws.append(0)
                print(f"[{system_address}] Global position is OK.")
                break

        await drone.telemetry.set_rate_position(50)
        await drone.telemetry.set_rate_attitude_euler(50)
        await drone.telemetry.set_rate_position_velocity_ned(50)
        
        asyncio.create_task(self.read_position_velocity(drone, self.get_connected_drone_count() - 1))
        asyncio.create_task(self.read_yaw(drone, self.get_connected_drone_count() - 1))
        asyncio.create_task(self.read_gps(drone, self.get_connected_drone_count() - 1))
        asyncio.create_task(self.read_drone_flight_mode(drone, self.get_connected_drone_count() - 1))


    async def read_position_velocity(self, drone: System, i):
        async for position in drone.telemetry.position_velocity_ned():
            self.__drone_positions[i] = position

    async def read_yaw(self, drone: System, i):
        async for attitude in drone.telemetry.attitude_euler():
            self.__drone_yaws[i] = attitude.yaw_deg

    async def read_drone_flight_mode(self, drone: System, i):
        if i > len(self.__drones_mode) - 1:
            self.__drones_mode.append(FlightMode.UNKNOWN)
        while True:
            drone = self.get_drones(i)
            drone_mode = drone.telemetry.flight_mode()
            mode = await drone_mode.__anext__()
            self.__drones_mode[i] = mode

    async def read_gps(self, drone: System, i):
        if i > len(self.__drones_gps) - 1:
            self.__drones_gps.append(0)
        while True:
            drone_position = drone.telemetry.position()
            drone_gps = await drone_position.__anext__()
            self.__drones_gps[i] = drone_gps
            await asyncio.sleep(0.1)

    async def arm(self, drone: System):
        await drone.action.arm()

    async def disarm(self, drone: System):
        await drone.action.disarm()

    async def takeoff(self, drone: System, meter):
        await drone.action.set_takeoff_altitude(meter)
        await drone.action.takeoff()
        await asyncio.sleep(8)

    async def land(self, drone: System):
        await drone.action.land()    
    
    async def return_to_launch(self, drone: System):
        await drone.action.return_to_launch()
    
    async def is_drone_in_air(self, drone: System):
        async for in_air in drone.telemetry.in_air():
            return in_air
    
    async def following_stop(self, follower: System):
        await follower.offboard.stop()

    async def leader_based_following_start_gnss(self, follower: System, x_body: float, y_body: float, z_body: float):
        followeri = 0
        for i in range(self.get_connected_drone_count()):
            if follower == self.get_drones(i):
                followeri = i
                break

        leader_yaw_deg = self.get_yaw_of_drones(self.__leaderi)

        await follower.offboard.set_velocity_ned(
            VelocityNedYaw(0.0, 0.0, 0.0, leader_yaw_deg)
        )

        await follower.offboard.start()

        await asyncio.sleep(1)

        pid_n = PID(kp=0.5, ki=0.05, kd=0.1)
        pid_e = PID(kp=0.5, ki=0.05, kd=0.1)
        pid_d = PID(kp=0.5, ki=0.05, kd=0.1)

        """
        followers_north = []
        followers_east = []
        followers_down = []

        targets_north = []
        targets_east = []
        targets_down = []

        timestamps = []
        """

        last_time = time.time()

        async for follower_gps in follower.telemetry.position():
            loop_start_time = time.time()
            dt = loop_start_time - last_time
            last_time = loop_start_time

            if dt < 1e-6:
                dt = 1e-6

            #timestamps.append(time.time())      
            
            leader_gps = self.get_drones_gps(self.__leaderi)
            leader_yaw_deg = self.get_yaw_of_drones(self.__leaderi)
            follower_mode = self.get_drones_mode(followeri)  

            print(f"Leader GPS ---> {leader_gps}")
            print(f"Follower GPS --> {follower_gps}")
            
            yaw_rad = math.radians(leader_yaw_deg)

            dx = x_body * math.cos(yaw_rad) - y_body * math.sin(yaw_rad)
            dy = x_body * math.sin(yaw_rad) + y_body * math.cos(yaw_rad)

            leader_north = self.lat_to_meter(leader_gps.latitude_deg)
            leader_east = self.long_to_meter(leader_gps.longitude_deg, leader_gps.latitude_deg)
            leader_down = leader_gps.absolute_altitude_m

            target_north = leader_north + dx
            target_east = leader_east + dy
            target_down = leader_down + z_body

            follower_north = self.lat_to_meter(follower_gps.latitude_deg)
            follower_east = self.long_to_meter(follower_gps.longitude_deg, follower_gps.latitude_deg)
            follower_down = follower_gps.absolute_altitude_m

            """
            targets_north.append(target_north)
            targets_east.append(target_east)
            targets_down.append(target_down)

            followers_north.append(follower_north)
            followers_east.append(follower_east)
            followers_down.append(follower_down)
            """

            error_north = target_north - follower_north
            error_east = target_east - follower_east
            error_down = target_down - follower_down
            
            final_north = pid_n.output(error_north, dt)
            final_east = pid_e.output(error_east, dt)
            final_down = pid_d.output(error_down, dt)

            if follower_mode != FlightMode.OFFBOARD:
                print(follower_mode)
                print("kirildi")
                break

            await follower.offboard.set_velocity_ned(
            VelocityNedYaw(
                north_m_s=final_north,
                east_m_s=final_east,
                down_m_s=-final_down,
                yaw_deg=leader_yaw_deg
            ))

            elapsed_time = time.time() - loop_start_time
            sleep_for = elapsed_time

            if sleep_for > 0:
                await asyncio.sleep(sleep_for)

        """
        import matplotlib.pyplot as plt

        t0 = timestamps[0]
        time_elapsed = [t - t0 for t in timestamps]
        
        # Grafik oluşturma
        plt.figure(figsize=(12, 10))
        plt.suptitle("PID Kontrol Simülasyonu: Konum Hataları", fontsize=16)

        # --- Kuzey (North) Ekseni Grafiği ---
        plt.subplot(3, 1, 1)
        plt.plot(time_elapsed, followers_north, label="Drone Mevcut Konum", color='blue')
        plt.plot(time_elapsed, targets_north, 'r--', label="Hedef Konum")
        plt.title("Kuzey Ekseni (North Axis)")
        plt.xlabel("Geçen Süre (s)")
        plt.ylabel("Hedef Metre")
        plt.legend()
        plt.grid(True)

        # --- Doğu (East) Ekseni Grafiği ---
        plt.subplot(3, 1, 2)
        plt.plot(time_elapsed, followers_east, label="Drone Mevcut Konum", color='blue')
        plt.plot(time_elapsed, targets_east, 'r--', label="Hedef Konum")
        plt.title("Doğu Ekseni (East Axis)")
        plt.xlabel("Geçen Süre (s)")
        plt.ylabel("Hedef Metre")
        plt.legend()
        plt.grid(True)

        # --- İrtifa (Down) Ekseni Grafiği ---
        plt.subplot(3, 1, 3)
        plt.plot(time_elapsed, followers_down, label="Drone Mevcut Konum", color='purple')
        plt.plot(time_elapsed, targets_down, 'r--', label="Hedef Konum")
        plt.title("İrtifa Ekseni (Down Axis)")
        plt.xlabel("Geçen Süre (s)")
        plt.ylabel("Hedef MEtre")
        plt.legend()
        plt.grid(True)

        # Grafikler arası boşluğu ayarla ve kaydet
        plt.tight_layout(rect=[0, 0.03, 1, 0.95])
        plt.savefig("pid_hedef.png")   
        """
