# Security and privacy

Run the server locally as a single trusted user. Do not expose its stdio interface as a network service. Use a trusted HTTPS endpoint under your control with access limited to the required read projection. Avoid general administrator credentials. The connector restricts its own requests. It cannot change the permissions of an RPC credential or limit other programs that can access your environment.

Keep the endpoint, CA file, environment, client and Python installation under your control. The MCP client can request a refresh. It cannot change the destination, submit an arbitrary RPC command or access a file by path. Credentials are used only for the configured connection. The transport does not follow redirects, disable certificate verification or retry on failure.

The operator and endpoint must trust each other. The parser is intended for normal responses from a trusted server. Resource limits do not sandbox a malicious endpoint. Sizes, timestamps, status and rates may be sensitive or identify activity. Even pseudonymous data can be correlated within a session. Your MCP client may transmit tool results to a model provider.

Never submit live queue data, URLs containing credentials, private hostnames, hashes, session logs or credentials. Report vulnerabilities through GitHub's private reporting feature. If unavailable, request a private contact channel without including details.
