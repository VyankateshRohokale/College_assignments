let numbers = [10, 25, 8, 33, 42, 17, 6, 51, 20, 14];

console.log("Numbers:", numbers);

console.log("Even numbers:");




for (let i = 0; i < numbers.length; i++)
{
    if (numbers[i] % 2 == 0)
    {

        console.log(numbers[i]);
    }
}

console.log("Odd numbers:");

for (let i = 0; i < numbers.length; i++)
{
    if (numbers[i] % 2 != 0)
    {
        console.log(numbers[i]);
    }

}

let largest = numbers[0];

for (let i = 0; i < numbers.length; i++)
{

    if (numbers[i] > largest)
    {

        largest = numbers[i];
    }
}

console.log("Largest number:", largest);

let smallest = numbers[0];

for (let i = 0; i < numbers.length; i++)
{
    if (numbers[i] < smallest)
    {
        smallest = numbers[i];
    }
}


console.log("Smallest number:", smallest);

let sum = 0;

for (let i = 0; i < numbers.length; i++)
{

    sum = sum + numbers[i];
}

console.log("Sum:", sum);

let squares = [];


for (let i = 0; i < numbers.length; i++)
{

    squares.push(numbers[i] * numbers[i]);
}

console.log("Squares:", squares);