# Redis connection troubleshooting

This is an example runbook for a local development environment.

## Connection refused

When a Redis client reports connection refused, check that the Redis service is running and that the configured host and port are reachable. The default Redis port is 6379. With Docker, confirm the host port is published. A container connecting to another container should use the service name on their shared network; localhost refers to the calling container itself.

## Connection timeout

For a Redis connection timeout, check network connectivity and firewall rules before increasing the timeout. Compare the hostname and port in the application configuration with the running service. Check whether the application expects TLS while the server exposes plain TCP, or the reverse. Collect the exact error, deployment topology and client configuration with secrets removed.

## Authentication failures

For NOAUTH or WRONGPASS, verify the configured username and password. Do not paste credentials into support tickets. Distinguish an authentication error from a connection timeout; they indicate different stages of the connection process.
