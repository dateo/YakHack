---
type: Howto
title: "How do I prepare OpenSearch ML for embeddings?"
description: "Register the all-MiniLM-L6-v2 sentence transformer in OpenSearch ML Commons, wait for the task and deploy the model on the ML node."
tags: [howto, opensearch, ml, embeddings]
status: draft
timestamp: "2026-12-03T12:00:00Z"
generated: {by: docs-agent/1, at: "2026-12-03T12:00:00Z"}
sources:
  - docker/docker-compose.yml
  - opensearch.py
---

# How do I prepare OpenSearch ML for embeddings?

Register the sentence transformer `all-MiniLM-L6-v2` with OpenSearch ML Commons, wait until the
registration task is `COMPLETED`, then deploy the model. The Compose stack runs a dedicated ML
node (`opensearch-ml`, `node.roles=ml`); YakHack's index `yakhack_index` has a `knn_vector`
field sized for the same model. These are working notes moved out of the README; ML Commons'
own example stack is
<https://github.com/opensearch-project/ml-commons/blob/main/docs/docker/docker-compose.yml>.

Run the requests in OpenSearch Dashboards' *Dev Tools*, or with `curl` against port 9200.

# How do I register the model?

```
POST _plugins/_ml/models/_register
{
  "name": "huggingface/sentence-transformers/all-MiniLM-L6-v2",
  "version": "1.0.1",
  "model_format": "TORCH_SCRIPT"
}
```

The answer names a task:

```json
{ "task_id": "<task id>", "status": "CREATED" }
```

# How do I know it is registered?

```
GET _plugins/_ml/tasks/<task id>
```

When `state` is `COMPLETED`, the answer holds the `model_id`:

```json
{
  "model_id": "<model id>",
  "task_type": "REGISTER_MODEL",
  "function_name": "TEXT_EMBEDDING",
  "state": "COMPLETED",
  "worker_node": ["<node id>"],
  "is_async": true
}
```

# How do I deploy it?

```
POST _plugins/_ml/models/<model id>/_deploy
```

This starts a `DEPLOY_MODEL` task; check it with `GET _plugins/_ml/tasks/<task id>` as above:

```json
{
  "task_id": "<task id>",
  "task_type": "DEPLOY_MODEL",
  "status": "CREATED"
}
```

# Citations

1. `docker/docker-compose.yml`: the service `opensearch-ml` with `node.roles=ml`.
2. `opensearch.py`: `init_open_search` loads `all-MiniLM-L6-v2` and sizes the `embedding` field of `yakhack_index`.
