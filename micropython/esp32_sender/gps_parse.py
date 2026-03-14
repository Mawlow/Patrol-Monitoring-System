# Minimal NMEA parser for GPS latitude/longitude (MicroPython)
# Reads $GPGGA or $GPRMC and extracts lat, lon.

def parse_nmea_line(line):
    """Parse a NMEA line. Returns (lat, lon) as float or (None, None) if not valid fix."""
    line = line.strip()
    if not line.startswith(b"$"):
        return None, None
    try:
        s = line.decode("ascii") if isinstance(line, bytes) else line
    except Exception:
        return None, None
    parts = s.split(",")
    if len(parts) < 10:
        return None, None
    # $GPGGA: 2=lat, 3=NS, 4=lon, 5=EW, 6=fix (0=no fix)
    if parts[0] in ("$GPGGA", "$GNGGA"):
        if parts[6] == "0" or not parts[2] or not parts[4]:
            return None, None
        lat = _nmea_to_deg(parts[2], parts[3])
        lon = _nmea_to_deg(parts[4], parts[5])
        if lat is not None and lon is not None:
            return lat, lon
    # $GPRMC: 3=lat, 4=NS, 5=lon, 6=EW, 2=status (A=active)
    if parts[0] in ("$GPRMC", "$GNRMC"):
        if parts[2] != "A" or not parts[3] or not parts[5]:
            return None, None
        lat = _nmea_to_deg(parts[3], parts[4])
        lon = _nmea_to_deg(parts[5], parts[6])
        if lat is not None and lon is not None:
            return lat, lon
    return None, None


def _nmea_to_deg(nmea_val, ns_ew):
    """Convert NMEA DDMM.MMMM and N/S E/W to decimal degrees."""
    if not nmea_val or not ns_ew:
        return None
    try:
        dot = nmea_val.find(".")
        if dot < 0:
            return None
        deg = int(nmea_val[: dot - 2])
        min_val = float(nmea_val[dot - 2 :])
        dec = deg + min_val / 60.0
        if ns_ew in ("S", "W"):
            dec = -dec
        return dec
    except Exception:
        return None
