pragma solidity ^0.6.0;
contract OldToken {
    mapping(address => uint256) public balanceOf;
    function transfer(address to, uint256 amount) public {
        require(balanceOf[msg.sender] - amount >= 0);
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
    }
}
