# Authentication

## User Authentication

User authentication is handled through Keycloak.

Keycloak is responsible for:

- User identity
- Roles
- Group membership
- Identity provider integration

## Runner Authentication

The Runner does not use Keycloak.

Runner authentication must remain independent and service-oriented:

- API key
- Service token
- No user session context

## Authorization Model

Access is group-based.

- Users inside a group have access to that group's Episodes
- Admin users can manage users, groups, permissions, and notification mappings
- Default users can create groups, upload Episodes, edit transcripts, and comment
- Read-only users can only view accessible content

## Separation Rule

Authentication systems must not be mixed.

The backend must treat user-authenticated requests and Runner-authenticated requests as separate trust paths.
