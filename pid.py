class PID():
    def __init__(self, kp, ki, kd, integral_limit=None):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.integral_limit = integral_limit
        self.last_error = 0
        self.integral = 0
    
    def output(self, error, dt):
        P = self.kp * error
        self.integral += error * dt

        if self.integral_limit is not None:
            if self.integral > self.integral_limit:
                self.integral = self.integral_limit
            elif self.integral < -self.integral_limit:
                self.integral = -self.integral_limit

        I = self.ki * self.integral
        D = (error - self.last_error) / dt
        D = self.kd * D

        PID = P + I + D
    
        self.last_error = error
        return PID
        
        
