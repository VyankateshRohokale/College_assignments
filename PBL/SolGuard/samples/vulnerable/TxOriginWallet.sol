// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract TxOriginWallet {
    address public owner;

    constructor() payable {
        owner = msg.sender;
    }

    receive() external payable {}

    // Phishable: a malicious contract the owner interacts with passes this check.
    function transferTo(address payable dest, uint256 amount) external {
        require(tx.origin == owner, "not owner");
        dest.transfer(amount);
    }
}
