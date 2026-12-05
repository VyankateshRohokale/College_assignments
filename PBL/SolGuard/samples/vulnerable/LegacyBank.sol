pragma solidity ^0.4.24;

contract LegacyBank {
    mapping(address => uint) public credit;

    function donate(address to) public payable {
        credit[to] = credit[to] + msg.value;
    }

    function withdraw(uint amount) public {
        if (credit[msg.sender] >= amount) {
            if (msg.sender.call.value(amount)()) {
                credit[msg.sender] -= amount;
            }
        }
    }
}
