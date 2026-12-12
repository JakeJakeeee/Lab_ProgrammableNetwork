# Week 9 — Protocol Comparison

| Feature | NETCONF | RESTCONF | gNMI |
|---|---|---|---|
| Transport and port | SSH, TCP 830 | HTTPS, TCP 443 | gRPC over HTTP/2, TCP 9339 |
| Encoding | XML | JSON (YANG/RFC 7951) | Protobuf with JSON_IETF values in this lab |
| Messages for the change | 5 requests + 5 replies = 10 | 2 requests + 2 replies = 4 | 1 Set request + 1 reply = 2 |
| Bytes, both ways, for the change | **2,081 bytes** | **Pending measurement** | **194 bytes** |
| What an error looks like | XML `rpc-error`, e.g. `data-exists` | HTTP error status and JSON error body, e.g. expected 409 Conflict for duplicate POST | gRPC status and message, e.g. `INVALID_ARGUMENT` for VLAN 5000 |
| What was all-or-nothing | Activation of the candidate via commit on one device | Each individual HTTP request, not the separate POST and PATCH together | All updates in one Set on one target |
| Can you stage a change and apply it later? | Yes, candidate datastore and commit | No native candidate/commit workflow | No native candidate/commit workflow |
| Can you be told when something changes? | Yes, with notification support; not tested here | Yes, with event stream support; not tested here | Yes, Subscribe STREAM/ON_CHANGE, demonstrated in the lab |
| You'd choose it for… | Controlled configuration changes requiring locking, validation and confirmed commit | Straightforward HTTP API integration and resource management | Compact atomic updates and continuous streaming telemetry |

## Byte-count calculations

### NETCONF — successful VLAN creation, session 13 at 10:07:23

| Operation | Request (bytes) | Reply (bytes) | Total (bytes) |
|---|---:|---:|---:|
| lock | 222 | 140 | 362 |
| edit-config | 526 | 140 | 666 |
| validate | 230 | 140 | 370 |
| commit | 177 | 140 | 317 |
| unlock | 226 | 140 | 366 |
| **Total** | **1,381** | **700** | **2,081** |

### RESTCONF — successful VLAN creation and port assignment

| Operation | Request (bytes) | Reply (bytes) | Total (bytes) |
|---|---:|---:|---:|
| POST (201) | Pending | Pending | Pending |
| PATCH (204) | Pending | Pending | Pending |
| **Total** | Pending | Pending | Pending |

The supplied excerpt does not include the original successful VLAN POST and port assignment PATCH. Retrieve them inside the container using:

```bash
grep -E 'RESTCONF (POST|PATCH).*→' sw1.log
```

Select the successful POST (201) and corresponding PATCH (204) assigning eth3 to VLAN 30 from the same run. Add their request and reply byte counts, and replace the pending entries above. Do not use the later PATCH requests to `/enabled`, which were part of the streaming experiment.

### gNMI — successful Set at 10:05:55

| Operation | Request (bytes) | Reply (bytes) | Total (bytes) |
|---|---:|---:|---:|
| Set (two updates) | 114 | 80 | 194 |
| **Total** | **114** | **80** | **194** |

Verification reads, session closure and Capabilities are excluded. NETCONF and RESTCONF counts represent whole messages as reported by the server; gNMI counts protobuf messages without gRPC framing. These are not full on-the-wire traffic measurements.

## Which protocol used the most bytes, and why?

Of the two protocols measured so far, NETCONF used more bytes: 2,081 compared with gNMI's 194. NETCONF used approximately 10.73 times as many counted bytes because it used verbose XML with RPC wrappers and five request/reply exchanges, whereas gNMI carried both updates in one compact protobuf Set. The overall ranking of all three protocols must be confirmed after adding the RESTCONF measurement.

## Does the difference matter for one change? What about 2,000 switches?

For one small VLAN configuration change, the message-size difference is usually insignificant, and reliability and transaction requirements are more important. For a counter collected every second from 2,000 switches, repeated message overhead can accumulate substantially and increase bandwidth and processing requirements. gNMI streaming can avoid repeated polling requests and its compact encoding can reduce message overhead. The configuration byte counts above should not be treated as measured telemetry message sizes.
