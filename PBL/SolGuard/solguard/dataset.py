"""Hand-written labelled training set: small Solidity contracts, one *target* function each.

label 1 = the target function is exploitable (a real vulnerability pattern), 0 = safe.
Every template is instantiated with three naming variants. Variants of one template share a
`group`, and the cross-validation in ml.py never splits a group across train/test, so renaming
cannot leak labels. Effective size: ~50 independent templates, ~150 samples. Small and written by
the same author as the detectors, so measured scores are optimistic; see README.
"""
from __future__ import annotations

from dataclasses import dataclass

H8 = "pragma solidity ^0.8.20;"
H8P = "pragma solidity 0.8.20;"
H6 = "pragma solidity ^0.6.12;"
H4 = "pragma solidity ^0.4.24;"

SAFEMATH_LIB = """library SafeMath {
    function add(uint256 a, uint256 b) internal pure returns (uint256 c) { c = a + b; require(c >= a); }
    function sub(uint256 a, uint256 b) internal pure returns (uint256) { require(b <= a); return a - b; }
}
"""

OWNER_PART = """    address public @own@;
    constructor() { @own@ = msg.sender; }
    modifier onlyOwner() { require(msg.sender == @own@, "not owner"); _; }
"""

# (id, label, target function, source)  -- @name@ placeholders are replaced per variant
_T: list[tuple[str, int, str, str]] = [
    # ------------------------------------------------------------------ vulnerable
    ("v_dao_reentrancy", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function deposit() public payable { @bal@[msg.sender] += msg.value; }
    function @wd@(uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@, "insufficient");
        (bool ok, ) = msg.sender.call{value: @amt@}("");
        require(ok, "send failed");
        @bal@[msg.sender] -= @amt@;
    }
}"""),
    ("v_legacy_call_value", 1, "@wd@", H4 + """
contract @C@ {
    mapping(address => uint) public @bal@;
    function deposit() public payable { @bal@[msg.sender] = @bal@[msg.sender] + msg.value; }
    function @wd@(uint @amt@) public {
        if (@bal@[msg.sender] >= @amt@) {
            if (msg.sender.call.value(@amt@)()) {
                @bal@[msg.sender] -= @amt@;
            }
        }
    }
}"""),
    ("v_withdraw_all_zero_after", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@() public {
        uint256 b = @bal@[msg.sender];
        require(b > 0);
        (bool ok, ) = msg.sender.call{value: b}("");
        require(ok);
        @bal@[msg.sender] = 0;
    }
}"""),
    ("v_claim_flag_after_call", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => bool) public claimed;
    uint256 public reward = 1 ether;
    function @wd@() external {
        require(!claimed[msg.sender], "already claimed");
        (bool ok, ) = payable(msg.sender).call{value: reward}("");
        require(ok);
        claimed[msg.sender] = true;
    }
}"""),
    ("v_reentrancy_nested_branch", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(uint256 @amt@) external {
        if (@bal@[msg.sender] >= @amt@) {
            (bool ok, ) = msg.sender.call{value: @amt@}("");
            if (ok) {
                @bal@[msg.sender] = @bal@[msg.sender] - @amt@;
            }
        }
    }
}"""),
    ("v_tx_origin_owner", 1, "transferOwnership", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    function transferOwnership(address newOwner) public {
        require(tx.origin == @own@, "not owner");
        @own@ = newOwner;
    }
}"""),
    ("v_tx_origin_wallet", 1, "sendTo", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    receive() external payable {}
    function sendTo(address payable dest, uint256 @amt@) public {
        require(tx.origin == @own@);
        dest.transfer(@amt@);
    }
}"""),
    ("v_unchecked_send", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(address payable to, uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        to.send(@amt@);
    }
}"""),
    ("v_unchecked_call", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(address to, uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        to.call{value: @amt@}("");
    }
}"""),
    ("v_unused_success_flag", 1, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(address to, uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        (bool ok, ) = to.call{value: @amt@}("");
    }
}"""),
    ("v_delegatecall_param", 1, "forward", H8 + """
contract @C@ {
    function forward(address target, bytes memory data) public returns (bytes memory) {
        (bool ok, bytes memory res) = target.delegatecall(data);
        require(ok);
        return res;
    }
}"""),
    ("v_delegatecall_setter", 1, "fallback", H8 + """
contract @C@ {
    address public impl;
    function setImpl(address a) public { impl = a; }
    fallback() external payable {
        (bool ok, ) = impl.delegatecall(msg.data);
        require(ok);
    }
}"""),
    ("v_selfdestruct_public", 1, "kill", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function deposit() public payable { @bal@[msg.sender] += msg.value; }
    function kill() public { selfdestruct(payable(msg.sender)); }
}"""),
    ("v_selfdestruct_balance_check", 1, "close", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function deposit() public payable { @bal@[msg.sender] += msg.value; }
    function close() external {
        require(@bal@[msg.sender] > 0, "no deposit");
        selfdestruct(payable(msg.sender));
    }
}"""),
    ("v_unprotected_setowner", 1, "setOwner", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    function setOwner(address n) public { @own@ = n; }
}"""),
    ("v_unprotected_drain", 1, "drain", H8 + """
contract @C@ {
    receive() external payable {}
    function drain(address payable to) external { to.transfer(address(this).balance); }
}"""),
    ("v_unprotected_mint", 1, "mint", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    uint256 public totalSupply;
    function mint(address to, uint256 @amt@) public {
        totalSupply += @amt@;
        @bal@[to] += @amt@;
    }
}"""),
    ("v_overflow_transfer", 1, "transfer", H4 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function transfer(address to, uint256 @amt@) public returns (bool) {
        @bal@[msg.sender] -= @amt@;
        @bal@[to] += @amt@;
        return true;
    }
}"""),
    ("v_overflow_batch", 1, "batchTransfer", H6 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function batchTransfer(address[] memory receivers, uint256 @amt@) public {
        uint256 total = receivers.length * @amt@;
        require(@bal@[msg.sender] >= total);
        @bal@[msg.sender] -= total;
        for (uint256 i = 0; i < receivers.length; i++) { @bal@[receivers[i]] += @amt@; }
    }
}"""),
    ("v_timestamp_random", 1, "play", H8 + """
contract @C@ {
    uint256 public pot;
    function play() public payable {
        uint256 r = uint256(keccak256(abi.encodePacked(block.timestamp, msg.sender))) % 10;
        if (r == 7) { payable(msg.sender).transfer(pot); }
    }
}"""),
    ("v_timestamp_equality", 1, "play", H4 + """
contract @C@ {
    address public winner;
    function play() public payable {
        if (now % 15 == 0) { winner = msg.sender; }
    }
}"""),
    ("v_dos_loop_pay", 1, "distribute", H8 + """
contract @C@ {
    address payable[] public investors;
    function join() public payable { investors.push(payable(msg.sender)); }
    function distribute() public {
        uint256 share = address(this).balance / investors.length;
        for (uint256 i = 0; i < investors.length; i++) { investors[i].transfer(share); }
    }
}"""),
    ("v_unbounded_loop_state", 1, "payAll", H8 + """
contract @C@ {
    address[] public users;
    mapping(address => uint256) public rewards;
    function join() public { users.push(msg.sender); }
    function payAll(uint256 x) public {
        for (uint256 i = 0; i < users.length; i++) { rewards[users[i]] += x; }
    }
}"""),
    # ------------------------------------------------------------------ safe
    ("s_cei_withdraw", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function deposit() public payable { @bal@[msg.sender] += msg.value; }
    function @wd@(uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@, "insufficient");
        @bal@[msg.sender] -= @amt@;
        (bool ok, ) = msg.sender.call{value: @amt@}("");
        require(ok, "send failed");
    }
}"""),
    ("s_nonreentrant_modifier", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    bool private locked;
    modifier nonReentrant() { require(!locked); locked = true; _; locked = false; }
    function @wd@(uint256 @amt@) public nonReentrant {
        require(@bal@[msg.sender] >= @amt@);
        (bool ok, ) = msg.sender.call{value: @amt@}("");
        require(ok);
        @bal@[msg.sender] -= @amt@;
    }
}"""),
    ("s_manual_mutex", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    uint256 private _status = 1;
    function @wd@(uint256 @amt@) public {
        require(_status == 1, "reentrant");
        _status = 2;
        require(@bal@[msg.sender] >= @amt@);
        (bool ok, ) = msg.sender.call{value: @amt@}("");
        require(ok);
        @bal@[msg.sender] -= @amt@;
        _status = 1;
    }
}"""),
    ("s_pull_payment", 0, "withdrawPayments", H8 + """
contract @C@ {
    mapping(address => uint256) public payments;
    function withdrawPayments() public {
        uint256 p = payments[msg.sender];
        payments[msg.sender] = 0;
        (bool ok, ) = msg.sender.call{value: p}("");
        require(ok);
    }
}"""),
    ("s_legacy_cei_safemath", 0, "@wd@", H4 + "\n" + SAFEMATH_LIB + """
contract @C@ {
    using SafeMath for uint256;
    mapping(address => uint256) public @bal@;
    function @wd@(uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] = @bal@[msg.sender].sub(@amt@);
        require(msg.sender.call.value(@amt@)());
    }
}"""),
    ("s_owner_check_inline", 0, "transferOwnership", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    function transferOwnership(address newOwner) public {
        require(msg.sender == @own@, "not owner");
        @own@ = newOwner;
    }
}"""),
    ("s_only_owner_modifier", 0, "setOwner", H8 + """
contract @C@ {
""" + OWNER_PART + """    function setOwner(address n) public onlyOwner { @own@ = n; }
}"""),
    ("s_checked_call", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(address to, uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        (bool ok, ) = to.call{value: @amt@}("");
        require(ok, "failed");
    }
}"""),
    ("s_transfer_after_update", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        payable(msg.sender).transfer(@amt@);
    }
}"""),
    ("s_delegatecall_fixed", 0, "fallback", H8 + """
contract @C@ {
    address public immutable implementation;
    constructor(address impl) { implementation = impl; }
    fallback() external payable {
        (bool ok, ) = implementation.delegatecall(msg.data);
        require(ok);
    }
}"""),
    ("s_delegatecall_owner_setter", 0, "fallback", H8 + """
contract @C@ {
    address public @own@;
    address public impl;
    constructor() { @own@ = msg.sender; }
    function setImpl(address a) public { require(msg.sender == @own@); impl = a; }
    fallback() external payable {
        (bool ok, ) = impl.delegatecall(msg.data);
        require(ok);
    }
}"""),
    ("s_selfdestruct_only_owner", 0, "kill", H8 + """
contract @C@ {
""" + OWNER_PART + """    function kill() public onlyOwner { selfdestruct(payable(@own@)); }
}"""),
    ("s_selfdestruct_inline_check", 0, "kill", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    function kill() external {
        require(msg.sender == @own@, "not owner");
        selfdestruct(payable(@own@));
    }
}"""),
    ("s_minter_role_mint", 0, "mint", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    mapping(address => bool) public isMinter;
    uint256 public totalSupply;
    function mint(address to, uint256 @amt@) public {
        require(isMinter[msg.sender], "not minter");
        totalSupply += @amt@;
        @bal@[to] += @amt@;
    }
}"""),
    ("s_owner_drain", 0, "withdrawAll", H8 + """
contract @C@ {
    address public @own@;
    constructor() { @own@ = msg.sender; }
    function withdrawAll() external {
        require(msg.sender == @own@);
        payable(@own@).transfer(address(this).balance);
    }
}"""),
    ("s_checked_08_transfer", 0, "transfer", H8P + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function transfer(address to, uint256 @amt@) public returns (bool) {
        require(@bal@[msg.sender] >= @amt@, "balance");
        @bal@[msg.sender] -= @amt@;
        @bal@[to] += @amt@;
        return true;
    }
}"""),
    ("s_safemath_pre08", 0, "transfer", H4 + "\n" + SAFEMATH_LIB + """
contract @C@ {
    using SafeMath for uint256;
    mapping(address => uint256) public @bal@;
    function transfer(address to, uint256 @amt@) public returns (bool) {
        @bal@[msg.sender] = @bal@[msg.sender].sub(@amt@);
        @bal@[to] = @bal@[to].add(@amt@);
        return true;
    }
}"""),
    ("s_overflow_checked_require", 0, "transfer", H4 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function transfer(address to, uint256 @amt@) public returns (bool) {
        require(@bal@[msg.sender] >= @amt@);
        require(@bal@[to] + @amt@ >= @bal@[to]);
        @bal@[msg.sender] -= @amt@;
        @bal@[to] += @amt@;
        return true;
    }
}"""),
    ("s_timestamp_deadline", 0, "contribute", H8 + """
contract @C@ {
    uint256 public deadline;
    mapping(address => uint256) public @bal@;
    function contribute() public payable {
        require(block.timestamp < deadline, "closed");
        @bal@[msg.sender] += msg.value;
    }
}"""),
    ("s_timestamp_assignment", 0, "ping", H8 + """
contract @C@ {
    mapping(address => uint256) public lastPing;
    function ping() public { lastPing[msg.sender] = block.timestamp; }
}"""),
    ("s_bounded_loop_paginated", 0, "payRange", H8 + """
contract @C@ {
    address[] public users;
    mapping(address => uint256) public rewards;
    function payRange(uint256 start, uint256 end, uint256 x) public {
        require(end - start <= 50, "batch too big");
        for (uint256 i = start; i < end && i < users.length; i++) { rewards[users[i]] += x; }
    }
}"""),
    ("s_loop_over_param_array", 0, "buyMany", H8 + """
contract @C@ {
    mapping(uint256 => uint256) public prices;
    function buyMany(uint256[] calldata ids) external payable {
        uint256 t;
        for (uint256 i = 0; i < ids.length; i++) { t += prices[ids[i]]; }
        require(msg.value == t, "wrong payment");
    }
}"""),
    ("s_view_balance_of", 0, "balanceOf", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function balanceOf(address a) public view returns (uint256) { return @bal@[a]; }
}"""),
    ("s_simple_deposit", 0, "deposit", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function deposit() public payable { @bal@[msg.sender] += msg.value; }
}"""),
    ("s_transfer_from_allowance", 0, "transferFrom", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    mapping(address => mapping(address => uint256)) public allowance;
    function transferFrom(address from, address to, uint256 @amt@) public returns (bool) {
        require(allowance[from][msg.sender] >= @amt@);
        require(@bal@[from] >= @amt@);
        allowance[from][msg.sender] -= @amt@;
        @bal@[from] -= @amt@;
        @bal@[to] += @amt@;
        return true;
    }
}"""),
    ("s_initializer_guarded", 0, "initialize", H8 + """
contract @C@ {
    bool private initialized;
    address public @own@;
    function initialize(address o) public {
        require(!initialized, "already initialized");
        initialized = true;
        @own@ = o;
    }
}"""),
    ("s_checked_send", 0, "@wd@", H8 + """
contract @C@ {
    mapping(address => uint256) public @bal@;
    function @wd@(address payable to, uint256 @amt@) public {
        require(@bal@[msg.sender] >= @amt@);
        @bal@[msg.sender] -= @amt@;
        bool sent = to.send(@amt@);
        require(sent, "send failed");
    }
}"""),
    ("s_owner_set_param", 0, "setFee", H8 + """
contract @C@ {
    address public @own@;
    uint256 public feeBps;
    constructor() { @own@ = msg.sender; }
    function setFee(uint256 f) public {
        require(msg.sender == @own@, "not owner");
        require(f <= 1000);
        feeBps = f;
    }
}"""),
    ("s_set_own_profile", 0, "setNickname", H8 + """
contract @C@ {
    mapping(address => string) public nickname;
    function setNickname(string memory n) public { nickname[msg.sender] = n; }
}"""),
    ("s_only_role_pause", 0, "pause", H8 + """
contract @C@ is Ownable {
    bool public paused;
    function pause() external onlyOwner { paused = true; }
}"""),
    ("s_loop_fixed_bound", 0, "bump", H8 + """
contract @C@ {
    uint256[10] public slots;
    function bump() public {
        for (uint256 i = 0; i < 10; i++) { slots[i] += 1; }
    }
}"""),
]

VARIANTS = [
    {"@C@": "Bank", "@bal@": "balances", "@wd@": "withdraw", "@amt@": "amount", "@own@": "owner"},
    {"@C@": "Vault", "@bal@": "deposits", "@wd@": "claim", "@amt@": "value", "@own@": "admin"},
    {"@C@": "Pool", "@bal@": "ledger", "@wd@": "redeem", "@amt@": "amt", "@own@": "governance"},
]


@dataclass(frozen=True)
class Sample:
    code: str
    label: int
    group: str
    target: str


def _apply(text: str, mapping: dict[str, str]) -> str:
    for k, v in mapping.items():
        text = text.replace(k, v)
    return text


def build_samples() -> list[Sample]:
    out = []
    for gid, label, target, code in _T:
        seen = set()
        for var in VARIANTS:
            c = _apply(code, var)
            tgt = _apply(target, var)
            if c in seen:
                continue
            seen.add(c)
            out.append(Sample(c, label, gid, tgt))
    return out
