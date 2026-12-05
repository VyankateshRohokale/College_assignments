# SolGuard report

Files scanned: **14** | Findings: **19** (10 high, 6 medium, 3 low)

| Severity | ID | Title | Location | ML |
|---|---|---|---|---|
| high | SG010 | Unbounded loop over a growing array | `samples/vulnerable/Payout.sol:14` | 99% |
| high | SG006 | Missing access control on privileged function | `samples/vulnerable/UnprotectedAdmin.sol:20` | 99% |
| high | SG001 | Reentrancy | `samples/vulnerable/LegacyBank.sol:12` | 98% |
| high | SG004 | Delegatecall to a user-controlled target | `samples/vulnerable/DelegateProxy.sol:26` | 98% |
| high | SG006 | Missing access control on privileged function | `samples/vulnerable/UnprotectedAdmin.sol:16` | 96% |
| high | SG002 | tx.origin used for authorization | `samples/vulnerable/TxOriginWallet.sol:15` | 94% |
| high | SG004 | Delegatecall to a user-controlled target | `samples/vulnerable/DelegateProxy.sol:20` | 92% |
| high | SG005 | Unprotected selfdestruct | `samples/vulnerable/SelfDestructable.sol:13` | 90% |
| high | SG005 | Unprotected selfdestruct | `samples/vulnerable/SelfDestructable.sol:19` | 82% |
| high | SG001 | Reentrancy | `samples/vulnerable/EtherBank.sol:17` | 72% |
| medium | SG007 | Integer overflow/underflow (no checked arithmetic) | `samples/vulnerable/OverflowToken.sol:14` | 100% |
| medium | SG003 | Unchecked low-level call | `samples/vulnerable/UncheckedCalls.sol:22` | 97% |
| medium | SG003 | Unchecked low-level call | `samples/vulnerable/UncheckedCalls.sol:15` | 94% |
| medium | SG007 | Integer overflow/underflow (no checked arithmetic) | `samples/vulnerable/LegacyBank.sol:7` | 94% |
| medium | SG006 | Missing access control on privileged function | `samples/vulnerable/UnprotectedAdmin.sol:24` | 86% |
| medium | SG008 | Block timestamp dependence | `samples/vulnerable/Lottery.sol:11` | 27% |
| low | SG009 | Floating pragma | `samples/vulnerable/EtherBank.sol:2` | n/a |
| low | SG009 | Floating pragma | `samples/vulnerable/LegacyBank.sol:1` | n/a |
| low | SG009 | Floating pragma | `samples/vulnerable/OverflowToken.sol:1` | n/a |

## SG010 Unbounded loop over a growing array (high)

`samples/vulnerable/Payout.sol:14` Payout.distribute

The loop on line 14 iterates over 'investors', which anyone can grow, and makes external calls inside the loop. One failing receiver blocks everyone's payout. Once the array is large enough the transaction exceeds the block gas limit and the function can never succeed again (denial of service).

**Fix:** Process the array in bounded batches, or switch to a pull-payment pattern.

_ML: 99% likely vulnerable (likely)_

```solidity
// let callers process a bounded slice instead of the whole array
uint256 public nextIndex;
function processBatch(uint256 maxItems) external {
    uint256 end = nextIndex + maxItems;
    if (end > items.length) end = items.length;
    for (uint256 i = nextIndex; i < end; i++) { /* work on items[i] */ }
    nextIndex = end;
}
// for payouts, let each user pull their own funds (withdraw pattern) instead of looping over transfers
```

## SG006 Missing access control on privileged function (high)

`samples/vulnerable/UnprotectedAdmin.sol:20` UnprotectedAdmin.sweep

sweep() is public and has no owner/role check, yet it sends out the whole contract balance. Anyone can call it.

**Fix:** Add an access-control modifier (onlyOwner, a role check) to the function.

_ML: 99% likely vulnerable (likely)_

```solidity
// declare once in the contract
modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

// then restrict the function
function sweep(address payable to) external onlyOwner {
```

## SG001 Reentrancy (high)

`samples/vulnerable/LegacyBank.sol:12` LegacyBank.withdraw

withdraw() makes a low-level call (line 12) and only afterwards updates credit (line 13). The receiver can call back into the contract before the update happens and repeat the action, for example withdrawing the same balance many times.

**Fix:** Follow checks-effects-interactions: update the state first, make the external call last. Also consider a nonReentrant guard.

_ML: 98% likely vulnerable (likely)_

```solidity
    function withdraw(uint amount) public {
        if (credit[msg.sender] >= amount) {
            credit[msg.sender] -= amount;
            if (msg.sender.call.value(amount)()) {
            }
        }
    }
```

## SG004 Delegatecall to a user-controlled target (high)

`samples/vulnerable/DelegateProxy.sol:26` DelegateProxy.execute

delegatecall runs foreign code with this contract's storage and balance, and the target address is a function parameter supplied by the caller. An attacker can point it at their own contract and overwrite owner variables or selfdestruct this contract.

**Fix:** Only delegatecall to a fixed, audited address set at deployment.

_ML: 98% likely vulnerable (likely)_

```solidity
// the logic contract is fixed at deployment and cannot be changed by callers
address private immutable LOGIC;
constructor(address logic) { LOGIC = logic; }

(bool success, ) = LOGIC.delegatecall(data);
require(success, "delegatecall failed");
```

## SG006 Missing access control on privileged function (high)

`samples/vulnerable/UnprotectedAdmin.sol:16` UnprotectedAdmin.setOwner

setOwner() is public and has no owner/role check, yet it changes the privileged variable 'owner'. Anyone can call it.

**Fix:** Add an access-control modifier (onlyOwner, a role check) to the function.

_ML: 96% likely vulnerable (likely)_

```solidity
// declare once in the contract
modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

// then restrict the function
function setOwner(address newOwner) external onlyOwner {
```

## SG002 tx.origin used for authorization (high)

`samples/vulnerable/TxOriginWallet.sol:15` TxOriginWallet.transferTo

tx.origin is the externally owned account that started the whole transaction, not the direct caller. A malicious contract can trick the owner into calling it and then act with the owner's tx.origin, passing this check.

**Fix:** Use msg.sender for authorization.

_ML: 94% likely vulnerable (likely)_

```solidity
        require(msg.sender == owner, "not owner");
```

## SG004 Delegatecall to a user-controlled target (high)

`samples/vulnerable/DelegateProxy.sol:20` DelegateProxy.fallback

delegatecall runs foreign code with this contract's storage and balance, and 'logic' can be changed by anyone through setLogic(). An attacker can point it at their own contract and overwrite owner variables or selfdestruct this contract.

**Fix:** Only delegatecall to a fixed, audited address set at deployment.

_ML: 92% likely vulnerable (likely)_

```solidity
// the logic contract is fixed at deployment and cannot be changed by callers
address private immutable LOGIC;
constructor(address logic) { LOGIC = logic; }

(bool success, ) = LOGIC.delegatecall(data);
require(success, "delegatecall failed");
```

## SG005 Unprotected selfdestruct (high)

`samples/vulnerable/SelfDestructable.sol:13` SelfDestructable.shutdown

shutdown() can be called by anyone and destroys the contract, sending its balance to a chosen address. A msg.sender check that only compares the caller to their own balance is not access control.

**Fix:** Restrict the function to the owner (or remove selfdestruct, which is deprecated).

_ML: 90% likely vulnerable (likely)_

```solidity
// declare once in the contract
modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

// then restrict the function
function shutdown() external onlyOwner {
```

## SG005 Unprotected selfdestruct (high)

`samples/vulnerable/SelfDestructable.sol:19` SelfDestructable.closeAccount

closeAccount() can be called by anyone and destroys the contract, sending its balance to a chosen address. A msg.sender check that only compares the caller to their own balance is not access control.

**Fix:** Restrict the function to the owner (or remove selfdestruct, which is deprecated).

_ML: 82% likely vulnerable (likely)_

```solidity
// declare once in the contract
modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

// then restrict the function
function closeAccount() external onlyOwner {
```

## SG001 Reentrancy (high)

`samples/vulnerable/EtherBank.sol:17` EtherBank.withdraw

withdraw() makes a low-level call (line 17) and only afterwards updates balances (line 19). The receiver can call back into the contract before the update happens and repeat the action, for example withdrawing the same balance many times.

**Fix:** Follow checks-effects-interactions: update the state first, make the external call last. Also consider a nonReentrant guard.

_ML: 72% likely vulnerable (likely)_

```solidity
    function withdraw(uint256 amount) external {
        require(balances[msg.sender] >= amount, "insufficient balance");
        balances[msg.sender] -= amount; // too late: receiver already re-entered
        (bool sent, ) = msg.sender.call{value: amount}("");
        require(sent, "transfer failed");
    }
```

## SG007 Integer overflow/underflow (no checked arithmetic) (medium)

`samples/vulnerable/OverflowToken.sol:14` OverflowToken.transfer

The pragma (^0.4.24) allows Solidity before 0.8, where + - * wrap around silently, and no SafeMath is used. transfer() does arithmetic on line 14; a huge value or a subtraction below zero can wrap and corrupt balances.

**Fix:** Compile with Solidity >=0.8 (checked arithmetic) or wrap operations in SafeMath.

_ML: 100% likely vulnerable (likely)_

```solidity
pragma solidity 0.8.24;  // checked arithmetic by default
// or, on older compilers: using SafeMath for uint256; x = x.sub(y);
```

## SG003 Unchecked low-level call (medium)

`samples/vulnerable/UncheckedCalls.sol:22` UncheckedCalls.payOut

.call() does not revert on failure and the success flag 'ok' is never checked. If the call fails the function carries on as if it had worked, so balances can be debited without the transfer happening.

**Fix:** Capture the success flag and revert when it is false.

_ML: 97% likely vulnerable (likely)_

```solidity
        (bool ok,) = to.call{ value: amount }("");
        require(success, "low-level call failed");
```

## SG003 Unchecked low-level call (medium)

`samples/vulnerable/UncheckedCalls.sol:15` UncheckedCalls.refund

.send() does not revert on failure and the return value is ignored. If the call fails the function carries on as if it had worked, so balances can be debited without the transfer happening.

**Fix:** Capture the success flag and revert when it is false.

_ML: 94% likely vulnerable (likely)_

```solidity
        bool success = to.send(amount);
        require(success, "send failed");
```

## SG007 Integer overflow/underflow (no checked arithmetic) (medium)

`samples/vulnerable/LegacyBank.sol:7` LegacyBank.donate

The pragma (^0.4.24) allows Solidity before 0.8, where + - * wrap around silently, and no SafeMath is used. donate() does arithmetic on line 7; a huge value or a subtraction below zero can wrap and corrupt balances.

**Fix:** Compile with Solidity >=0.8 (checked arithmetic) or wrap operations in SafeMath.

_ML: 94% likely vulnerable (likely)_

```solidity
pragma solidity 0.8.24;  // checked arithmetic by default
// or, on older compilers: using SafeMath for uint256; x = x.sub(y);
```

## SG006 Missing access control on privileged function (medium)

`samples/vulnerable/UnprotectedAdmin.sol:24` UnprotectedAdmin.mint

mint() is public and has no owner/role check, yet it creates new tokens for any caller. Anyone can call it.

**Fix:** Add an access-control modifier (onlyOwner, a role check) to the function.

_ML: 86% likely vulnerable (likely)_

```solidity
// declare once in the contract
modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }

// then restrict the function
function mint(address to, uint256 amount) external onlyOwner {
```

## SG008 Block timestamp dependence (medium)

`samples/vulnerable/Lottery.sol:11` Lottery.enter

block.timestamp is used as a source of randomness. Validators can shift the timestamp by several seconds, so outcomes that depend on exact values or on it as randomness can be influenced.

**Fix:** Do not use timestamps for randomness or exact-equality checks; use a verifiable randomness source (e.g. Chainlink VRF) and keep time windows coarse.

_ML: 27% likely vulnerable (unlikely)_

```solidity
// use ranges with a safety margin, never == on time
require(block.timestamp >= start + 15 minutes, "too early");
```

## SG009 Floating pragma (low)

`samples/vulnerable/EtherBank.sol:2` 

'pragma solidity ^0.8.0;' accepts many compiler versions, so the code you tested may not be the code that gets deployed.

**Fix:** Pin the exact compiler version you tested with.

```solidity
pragma solidity 0.8.0;
```

## SG009 Floating pragma (low)

`samples/vulnerable/LegacyBank.sol:1` 

'pragma solidity ^0.4.24;' accepts many compiler versions, so the code you tested may not be the code that gets deployed.

**Fix:** Pin the exact compiler version you tested with.

```solidity
pragma solidity 0.4.24;
```

## SG009 Floating pragma (low)

`samples/vulnerable/OverflowToken.sol:1` 

'pragma solidity ^0.4.24;' accepts many compiler versions, so the code you tested may not be the code that gets deployed.

**Fix:** Pin the exact compiler version you tested with.

```solidity
pragma solidity 0.4.24;
```

