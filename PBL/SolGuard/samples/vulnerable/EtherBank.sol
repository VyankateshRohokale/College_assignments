// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/// Classic DAO-style bank: pays out first, updates the balance afterwards.
contract EtherBank {
    mapping(address => uint256) public balances;

    event Deposited(address indexed who, uint256 amount);

    function deposit() external payable {
        balances[msg.sender] += msg.value;
        emit Deposited(msg.sender, msg.value);
    }

    function withdraw(uint256 amount) external {
        require(balances[msg.sender] >= amount, "insufficient balance");
        (bool sent, ) = msg.sender.call{value: amount}("");
        require(sent, "transfer failed");
        balances[msg.sender] -= amount; // too late: receiver already re-entered
    }

    function totalHeld() external view returns (uint256) {
        return address(this).balance;
    }
}
