// SPDX-License-Identifier: MIT
pragma solidity 0.8.20;
contract PiggyBankFixed {
    mapping(address => uint256) public saved;
    function save() external payable { saved[msg.sender] += msg.value; }
    function withdrawAll() external {
        uint256 amount = saved[msg.sender];
        saved[msg.sender] = 0;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "failed");
    }
}
