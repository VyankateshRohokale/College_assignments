// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;

contract SelfDestructable {
    mapping(address => uint256) public deposits;

    function deposit() external payable {
        deposits[msg.sender] += msg.value;
    }

    // Anyone can destroy the contract and take the funds.
    function shutdown() external {
        selfdestruct(payable(msg.sender));
    }

    // Looks guarded, but "caller has a deposit" is not authorization.
    function closeAccount() external {
        require(deposits[msg.sender] > 0, "no deposit");
        selfdestruct(payable(msg.sender));
    }
}
