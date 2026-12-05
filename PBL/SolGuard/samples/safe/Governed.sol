// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

abstract contract Ownable {
    address public owner;

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    function transferOwnership(address next) external onlyOwner {
        owner = next;
    }
}

contract Governed is Ownable {
    bool private initialized;
    uint256 public feeBps;
    address public immutable implementation;

    constructor(address impl) {
        implementation = impl;
    }

    function initialize(address first) external {
        require(!initialized, "already initialized");
        initialized = true;
        owner = first;
    }

    function setFee(uint256 bps) external onlyOwner {
        require(bps <= 1000, "fee too high");
        feeBps = bps;
    }

    // Fixed, immutable target.
    fallback() external payable {
        (bool ok, ) = implementation.delegatecall(msg.data);
        require(ok, "delegate failed");
    }
}
