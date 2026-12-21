variable "account_id" {
  description = "The only AWS account this stack may touch."
  type        = string
}

variable "region" {
  description = "Must be the region of the CloudFormation access stack."
  type        = string
  default     = "us-east-2"
}

variable "latitude" {
  type = number
  validation {
    condition     = abs(var.latitude) <= 90
    error_message = "Latitude must be between -90 and 90."
  }
}

variable "longitude" {
  description = "Negative in the Americas."
  type        = number
  validation {
    condition     = abs(var.longitude) <= 180
    error_message = "Longitude must be between -180 and 180."
  }
}

variable "min_temp_f" {
  description = "The plug is on at or above this temperature, if it is dry."
  type        = number
  default     = 60
}

variable "shelly_host" {
  description = "Shelly Cloud server, without https://, e.g. shelly-123-eu.shelly.cloud."
  type        = string
  validation {
    condition     = can(regex("^[a-zA-Z0-9.-]+$", var.shelly_host))
    error_message = "Give only the host name: no https://, port or path."
  }
}

variable "shelly_device_id" {
  type = string
}
