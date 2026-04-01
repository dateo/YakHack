# Notifications

## Purpose

YakHack emits asynchronous notifications when important assignment or processing events occur.

## Channels

- WebPush
- Email
- Webhook

## Events

- `group_assigned`
- `episode_assigned`
- `episode_updated`
- `transcription_completed`

## Architecture

The notification system should be centered around one service that:

- receives domain events
- resolves configured channel mappings
- sends notifications asynchronously
- retries failed deliveries

## Configuration

Notification routing is defined by administrators as an event-to-channel mapping.

## Design Rules

- Notification execution must be non-blocking
- Retries should be isolated from the main request or processing flow
- Delivery concerns should not be mixed into unrelated business logic
