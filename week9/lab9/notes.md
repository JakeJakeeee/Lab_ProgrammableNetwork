# Week 9 Lab Notes — NETCONF, RESTCONF and gNMI

## Step 0 — Lab setup

Two simulated switches were hosted in the same Docker container (`nlab`). Terminal 1 was used to send configuration requests, Terminal 2 to monitor switch logs, and Terminal 3 to hold locks, check configuration and subscribe to updates.

| Switch | Address | Initial VLANs |
|---|---|---|
| sw1 (access) | 127.0.0.11 | 1 default, 10 users |
| sw2 (core) | 127.0.0.12 | 1 default, 10 users, 30 legacy-printers |

The objective was to create VLAN 30 named `cameras` and assign eth3 on sw1 to it using three protocols that access the same YANG-modelled device data.

## Step 1 — NETCONF by hand

- The candidate capability (`urn:ietf:params:netconf:capability:candidate:1.0`) indicates that changes can be staged before being committed to running.
- The confirmed-commit capability indicates that a temporary commit can be automatically rolled back if it is not confirmed.
- The implemented YANG module is `example-vlans`.
- `get-config` retrieves configuration data only, while `get` can retrieve both configuration and operational state, such as `oper-status`.
- The `message-id` associates an RPC reply with the corresponding request.

## Step 2 — NETCONF from Python

The configuration workflow was `lock → edit-config → validate → commit → unlock`, followed by `get-config` to verify running. The logs show successful operations. Candidate is a staging datastore, while running contains the active configuration. Validation checks the candidate against the YANG model; commit activates it.

### Merge, create and validation

The expected behaviour of the earlier tests (their individual replies were not included in the supplied excerpt) is:

- Repeating a merge succeeds because the requested configuration can be merged into existing data without duplicating VLAN 30. This demonstrates idempotency for this change.
- Using `create` on an existing VLAN returns `data-exists`. This is useful for avoiding accidental overwrites.
- The name `Cameras` violates the lab's lowercase VLAN naming constraint. The invalid edit or validation should fail before commit.
- Direct editing of running is refused because the lab device does not advertise `:writable-running`. Changes must be staged in candidate and committed.

### Locking

Terminal 3 acquired the candidate lock using NETCONF and held it with `--hold-lock 120`. Pressing Ctrl-C ended the holding script. A competing NETCONF client should receive a lock-related error identifying the owning session; a RESTCONF write is also refused while the lock is held in this lab. The exact competing-client error replies were not included in the supplied excerpt.

Locking provides concurrency control and prevents competing configuration changes. It is different from validation, which checks configuration correctness.

### Confirmed commit

During the 60-second confirmed commit experiment, repeated RESTCONF GET checks of VLAN 30 returned HTTP 200, then HTTP 404. This shows that VLAN 30 was temporarily active and subsequently removed by rollback when it was not confirmed.

For a non-persistent confirmed commit, ending the owning NETCONF session before confirmation also causes rollback. The separate Ctrl-C rollback result was not included in the supplied logs.

Confirmed commit is useful for remote changes that might disconnect the administrator: the device can restore the previous configuration without a client-issued rollback.

## Step 3 — RESTCONF

RESTCONF uses HTTPS requests to access YANG-modelled resources. `content=config` excludes operational state (for example, `member-count` and `oper-status`). The lab uses self-signed certificates, so curl's `-k` option skips verification for this isolated exercise.

The lab's expected VLAN creation sequence is a POST returning 201 Created with a Location header, followed by a PATCH returning 204 No Content. The individual earlier creation and error replies were not present in the supplied logs, so the following are protocol expectations to check against the original output:

- Repeating POST on an existing VLAN should return 409 Conflict, similar to NETCONF `create`.
- An invalid name should produce a validation error (typically HTTP 400). RESTCONF error bodies and NETCONF `rpc-error` can share fields such as `error-type`, `error-tag` and `error-message`; compare the original replies for the exact fields.
- When POST creates VLAN 30 but the PATCH for nonexistent eth9 fails, VLAN 30 remains because the operations are separate requests. The client needs a compensating DELETE to clean up, and another client may observe the partial configuration before cleanup.

Later logs directly showed RESTCONF PATCH requests disabling and enabling eth3, both returning 204. A RESTCONF DELETE on sw2 also returned 204 when removing the legacy VLAN 30.

## Step 4 — gNMI

* **Capabilities:** Discovers supported models and encodings.
* **Set:** Creates VLAN 30 (cameras) and assigns eth3 to it
  in a single request. The total message size was 194 bytes
  (114 bytes in, 80 bytes out).

* **Atomicity (`--also-bad`):** Adding VLAN 5000 fails with
  gRPC status `INVALID_ARGUMENT` because the VLAN ID is outside
  the allowed range. Neither of the two valid updates is applied.
  Unlike the separate RESTCONF requests, a single gNMI `Set`
  is all-or-nothing.

* **Streaming telemetry (`--subscribe`):**
  * Subscribing to `/ports/port[name=eth3]/oper-status` returns
    the initial state `up` with `sync_response: true`.
  * Disabling and enabling eth3 through RESTCONF produces
    live updates: `up → down → up`, without polling.
  * Subscribing to `/vlans` and running `nc_vlan.py` streams
    the new VLAN 30 update with ID 30, name `cameras` and
    `member-count` of 1.

* **Conclusion:** NETCONF, RESTCONF and gNMI share the same
  underlying device data. Changes made through one protocol
  can be observed through another.

## Step 5 — Protocol comparison

See `compare.md` for the comparison table and measured message sizes. The available logs provide 2,081 bytes for NETCONF and 194 bytes for gNMI. The original RESTCONF creation POST and port assignment PATCH measurements still need to be retrieved from `sw1.log`.

## Step 6 — Two-switch configuration

### Unsafe script (`two_switches.py`)

sw1 committed successfully at 10:08:49. sw2 rejected the edit at 10:08:50 with `data-exists: Node "vlan" to be created already exists.` The resulting network had VLAN 30 named `cameras` on sw1 and `legacy-printers` on sw2. Although each device has its own atomic commit, the overall network change was not atomic. sw1 was subsequently cleaned up using `nc_vlan.py --delete`.

### Safe workflow

The safe workflow consists of four phases:

1. **Prepare:** Lock, edit and validate the configuration on both switches.
2. **Decide:** Proceed only if both switches are successfully prepared. Otherwise, discard the changes and release the locks.
3. **Commit:** Apply the changes temporarily with a 30-second timeout.
4. **Confirm:** Confirm the changes to make them permanent.

| Run | Observation | sw1 VLAN 30 | sw2 VLAN 30 |
|---|---|---|---|
| Unsafe | sw1 committed but sw2 failed. | cameras | legacy-printers |
| safe-1 | sw2 failed during preparation, so all staged changes were discarded. | Absent | legacy-printers |
| safe-2 | Both switches committed but rolled back after 30 seconds without confirmation. | Absent | Absent |
| safe-3 | Both switches successfully committed and confirmed. | cameras | cameras |

### Observations

- **Unsafe:** The network became inconsistent because sw1 committed before sw2 failed.
- **safe-1:** Neither switch changed its running configuration because sw2 failed during preparation.
- **safe-2:** Both switches automatically rolled back after 30 seconds because no confirmation was received.
- **safe-3:** Both switches successfully retained VLAN 30 as cameras.

The safe workflow reduces the risk of inconsistent configurations across multiple switches. However, it does not guarantee network-wide atomicity.

The results were saved in `safe-1.txt`, `safe-2.txt` and `safe-3.txt`.

### Final questions

**1. Could you write this script with RESTCONF alone? What's missing?**

A multi-device configuration script can be written using RESTCONF, but standard RESTCONF does not provide the NETCONF-style candidate, explicit datastore lock and confirmed-commit workflow used here. The client would need to coordinate changes, maintain backups and implement compensating operations. If the client crashes, its cleanup may never run. Individual RESTCONF requests can be atomic, but separate requests and devices are not automatically one transaction.

**2. With gNMI alone? What does its atomic Set give you, and what doesn't it?**

A gNMI script can configure multiple switches, and a single Set guarantees that its updates on one target succeed or fail together. However, that atomicity does not extend across different Set requests or different switches. Standard gNMI does not provide the candidate and confirmed-commit workflow used here. If sw1 succeeds and sw2 fails, sw1 needs a separate recovery operation.

**3. Your script crashes between phase 3 and phase 4. What happens to the switches, and why? What if it crashes after confirming sw1 but before confirming sw2?**

If neither switch has received confirmation, both restore their previous running configurations when the confirmation timers expire, or earlier when their non-persistent NETCONF sessions terminate. This protects against retaining the temporary configuration after a controller failure. sw1 retains its confirmed configuration, while sw2 rolls back its unconfirmed configuration. Assuming both initially had no VLAN 30, sw1 ends up with `cameras` and sw2 has no VLAN 30. The network becomes inconsistent again. Confirmed commit reduces risk but does not guarantee network-wide atomicity.

## Wrap up

**1. The switch's hello offered base:1.1, but your hand-typed session used `]]>]]>`. Why? What does ncclient use?**

The hand-typed client hello only advertised NETCONF base:1.0,
so the session used the `]]>]]>` end-of-message marker.
ncclient negotiated base:1.1 and used chunked framing instead.

**2. When would you rather get create's data-exists error than merge's silent success?**

When creating a new resource that must not already exist.
The `data-exists` error prevents accidentally modifying an
existing configuration, such as VLAN 30 `legacy-printers`
on sw2.

**3. RESTCONF applied half your change in Step 3; gNMI applied none of it in Step 4. Which behaviour does automation that runs again and again want, and why?**

Automation prefers gNMI's all-or-nothing behaviour because
it prevents partial configurations. If an update fails,
the original configuration remains unchanged, making
retries safer and easier. Idempotent operations also help
repeated automation achieve the same desired state.

**4. The lock in Step 2 stopped RESTCONF too. Why must a device's locks apply across all its protocols?**

NETCONF, RESTCONF and gNMI share the same underlying device
data. Locks must apply across all protocols to prevent
other clients from bypassing the lock, interfering with
configuration changes or causing inconsistent configurations.

**5. Where in Week 10's automation at scale would you use a confirmed commit?**

Confirmed commit is useful when deploying configuration
changes across many network devices, especially risky
changes involving management IP addresses, routing or ACLs. 
The automation controller can temporarily apply the changes,
verify connectivity and confirm them if successful.
If verification fails or the controller loses connectivity,
unconfirmed changes automatically roll back. 
However, confirmed commit does not guarantee atomicity
across multiple devices.

## Conclusion

This lab demonstrates the differences between NETCONF's staged configuration workflow, RESTCONF's HTTP resource operations and gNMI's atomic Set and streaming telemetry. Locks prevent competing writes, validation checks model constraints, and confirmed commits allow automatic recovery. The key lesson is that device-level atomicity does not guarantee network-level atomicity.
