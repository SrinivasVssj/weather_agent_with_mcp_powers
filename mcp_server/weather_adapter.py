"""Weather Adapter for Open-Meteo API.

This module provides HTTP client functionality to interact with the Open-Meteo API,
offering weather data retrieval and analysis capabilities.
"""

import requests
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, Tuple


class WeatherAdapter:
    """HTTP adapter for Open-Meteo weather API."""

    BASE_URL = "https://api.open-meteo.com/v1"
    GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

    def __init__(self):
        """Initialize the weather adapter."""
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Databricks-Weather-MCP/1.0"
        })

    def _parse_location(self, location: str) -> Tuple[float, float]:
        """Parse location string to latitude/longitude coordinates.

        Args:
            location: Either "lat,lon" format or city name

        Returns:
            Tuple of (latitude, longitude)

        Raises:
            ValueError: If location cannot be parsed or geocoded
        """
        # Check if already in lat,lon format
        if "," in location:
            try:
                parts = location.split(",")
                lat = float(parts[0].strip())
                lon = float(parts[1].strip())
                return lat, lon
            except (ValueError, IndexError) as e:
                raise ValueError(f"Invalid lat,lon format: {location}") from e

        # Geocode city name
        try:
            response = self.session.get(
                self.GEOCODING_URL,
                params={"name": location, "count": 1, "language": "en", "format": "json"},
                timeout=10
            )
            response.raise_for_status()
            data = response.json()

            if not data.get("results"):
                raise ValueError(f"Location not found: {location}")

            result = data["results"][0]
            return result["latitude"], result["longitude"]

        except requests.RequestException as e:
            raise ValueError(f"Geocoding failed for {location}: {str(e)}") from e

    def _weathercode_to_description(self, code: int) -> str:
        """Convert WMO weather code to human-readable description.

        Args:
            code: WMO weather code

        Returns:
            Weather description string
        """
        weather_codes = {
            0: "Clear sky",
            1: "Mainly clear",
            2: "Partly cloudy",
            3: "Overcast",
            45: "Foggy",
            48: "Depositing rime fog",
            51: "Light drizzle",
            53: "Moderate drizzle",
            55: "Dense drizzle",
            56: "Light freezing drizzle",
            57: "Dense freezing drizzle",
            61: "Slight rain",
            63: "Moderate rain",
            65: "Heavy rain",
            66: "Light freezing rain",
            67: "Heavy freezing rain",
            71: "Slight snow",
            73: "Moderate snow",
            75: "Heavy snow",
            77: "Snow grains",
            80: "Slight rain showers",
            81: "Moderate rain showers",
            82: "Violent rain showers",
            85: "Slight snow showers",
            86: "Heavy snow showers",
            95: "Thunderstorm",
            96: "Thunderstorm with slight hail",
            99: "Thunderstorm with heavy hail"
        }
        return weather_codes.get(code, f"Unknown weather code: {code}")

    def get_current_weather(self, location: str) -> Dict[str, Any]:
        """Get current weather conditions for a location.

        Args:
            location: City name or "lat,lon" coordinates

        Returns:
            Dictionary with current weather data:
            {
                "location": str,
                "temperature": float,
                "conditions": str,
                "humidity": int,
                "wind_speed": float,
                "timestamp": str
            }

        Raises:
            ValueError: If location is invalid
            RuntimeError: If API request fails
        """
        try:
            lat, lon = self._parse_location(location)

            response = self.session.get(
                f"{self.BASE_URL}/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph"
                },
                timeout=10
            )
            response.raise_for_status()
            data = response.json()

            current = data["current"]
            return {
                "location": location,
                "latitude": lat,
                "longitude": lon,
                "temperature": current["temperature_2m"],
                "conditions": self._weathercode_to_description(current["weather_code"]),
                "humidity": current["relative_humidity_2m"],
                "wind_speed": current["wind_speed_10m"],
                "timestamp": current["time"]
            }

        except ValueError:
            raise
        except requests.RequestException as e:
            raise RuntimeError(f"Weather API request failed: {str(e)}") from e

    def get_forecast(self, location: str, days: int = 7) -> Dict[str, Any]:
        """Get weather forecast for a location.

        Args:
            location: City name or "lat,lon" coordinates
            days: Number of days to forecast (1-16, default 7)

        Returns:
            Dictionary with forecast data:
            {
                "location": str,
                "forecast": [
                    {
                        "date": str,
                        "temperature_max": float,
                        "temperature_min": float,
                        "conditions": str,
                        "precipitation_probability": int,
                        "precipitation_sum": float
                    },
                    ...
                ]
            }

        Raises:
            ValueError: If location is invalid or days out of range
            RuntimeError: If API request fails
        """
        if not 1 <= days <= 16:
            raise ValueError("Days must be between 1 and 16")

        try:
            lat, lon = self._parse_location(location)

            response = self.session.get(
                f"{self.BASE_URL}/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
                    "temperature_unit": "fahrenheit",
                    "timezone": "auto",
                    "forecast_days": days
                },
                timeout=10
            )
            response.raise_for_status()
            data = response.json()

            daily = data["daily"]
            forecast = []
            for i in range(len(daily["time"])):
                forecast.append({
                    "date": daily["time"][i],
                    "temperature_max": daily["temperature_2m_max"][i],
                    "temperature_min": daily["temperature_2m_min"][i],
                    "conditions": self._weathercode_to_description(daily["weather_code"][i]),
                    "precipitation_probability": daily["precipitation_probability_max"][i],
                    "precipitation_sum": daily["precipitation_sum"][i]
                })

            return {
                "location": location,
                "latitude": lat,
                "longitude": lon,
                "forecast": forecast
            }

        except ValueError:
            raise
        except requests.RequestException as e:
            raise RuntimeError(f"Weather API request failed: {str(e)}") from e

    def predict_umbrella_needed(self, location: str, target_date: Optional[str] = None) -> Dict[str, Any]:
        """Predict if an umbrella is needed based on precipitation forecast.

        Applies a heuristic:
        - >= 60% precipitation probability: umbrella recommended
        - 40-59% precipitation probability: umbrella suggested
        - < 40% precipitation probability: umbrella not needed

        Args:
            location: City name or "lat,lon" coordinates
            target_date: Date string in YYYY-MM-DD format (default: tomorrow)

        Returns:
            Dictionary with umbrella prediction:
            {
                "location": str,
                "date": str,
                "umbrella_needed": bool,
                "recommendation": str,
                "precipitation_probability": int,
                "precipitation_sum": float,
                "conditions": str
            }

        Raises:
            ValueError: If location is invalid or date format is wrong
            RuntimeError: If API request fails
        """
        try:
            # Parse target date
            if target_date:
                try:
                    target = datetime.strptime(target_date, "%Y-%m-%d").date()
                except ValueError as e:
                    raise ValueError(f"Invalid date format. Use YYYY-MM-DD: {target_date}") from e
            else:
                target = (datetime.now() + timedelta(days=1)).date()

            # Get forecast for enough days to cover target date
            today = datetime.now().date()
            days_ahead = (target - today).days

            if days_ahead < 0:
                raise ValueError("Target date cannot be in the past")
            if days_ahead > 15:
                raise ValueError("Target date must be within 16 days")

            forecast_data = self.get_forecast(location, days=min(days_ahead + 2, 16))

            # Find the matching date in forecast
            target_str = target.strftime("%Y-%m-%d")
            day_forecast = None
            for day in forecast_data["forecast"]:
                if day["date"] == target_str:
                    day_forecast = day
                    break

            if not day_forecast:
                raise ValueError(f"Forecast not available for {target_str}")

            # Apply umbrella heuristic
            precip_prob = day_forecast["precipitation_probability"]
            if precip_prob >= 60:
                umbrella_needed = True
                recommendation = "Yes, bring an umbrella - high chance of rain"
            elif precip_prob >= 40:
                umbrella_needed = True
                recommendation = "Consider bringing an umbrella - moderate chance of rain"
            else:
                umbrella_needed = False
                recommendation = "No umbrella needed - low chance of rain"

            return {
                "location": location,
                "latitude": forecast_data["latitude"],
                "longitude": forecast_data["longitude"],
                "date": target_str,
                "umbrella_needed": umbrella_needed,
                "recommendation": recommendation,
                "precipitation_probability": precip_prob,
                "precipitation_sum": day_forecast["precipitation_sum"],
                "conditions": day_forecast["conditions"],
                "temperature_max": day_forecast["temperature_max"],
                "temperature_min": day_forecast["temperature_min"]
            }

        except ValueError:
            raise
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"Umbrella prediction failed: {str(e)}") from e
