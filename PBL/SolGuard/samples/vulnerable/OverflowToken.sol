pragma solidity ^0.4.24;

contract OverflowToken {
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    function OverflowToken(uint256 initial) public {
        balanceOf[msg.sender] = initial;
        totalSupply = initial;
    }

    // No balance check and no SafeMath: sending more than you hold wraps to a huge balance.
    function transfer(address to, uint256 value) public returns (bool) {
        balanceOf[msg.sender] -= value;
        balanceOf[to] += value;
        return true;
    }
}
