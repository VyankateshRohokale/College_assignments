// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

contract SafeVault {
    address public immutable owner;
    mapping(address => uint256) public shares;
    address[] public holders;

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    constructor() {
        owner = msg.sender;
    }

    function deposit() external payable {
        if (shares[msg.sender] == 0) holders.push(msg.sender);
        shares[msg.sender] += msg.value;
    }

    function withdraw(uint256 amount) external {
        require(shares[msg.sender] >= amount, "insufficient");
        shares[msg.sender] -= amount;
        (bool ok, ) = payable(msg.sender).call{value: amount}("");
        require(ok, "send failed");
    }

    function emergencyWithdraw(address payable to) external onlyOwner {
        to.transfer(address(this).balance);
    }

    function close() external onlyOwner {
        selfdestruct(payable(owner));
    }

    // Paginated: bounded work per call.
    function credit(uint256 start, uint256 end, uint256 bonus) external onlyOwner {
        require(end - start <= 50, "batch too large");
        for (uint256 i = start; i < end && i < holders.length; i++) {
            shares[holders[i]] += bonus;
        }
    }
}
