let marks = [10, 20, 30, 40, 50, 60, 70, 80, 90];

console.log("Student marks:", marks);

let highest = marks[0];

let lowest = marks[0];

let total = 0;

for (let i = 0; i < marks.length; i++) 
{

    if (marks[i] > highest) 
    {
        highest = marks[i];
    }

    if (marks[i] < lowest) 
    {
        lowest = marks[i];
    }

    total = total + marks[i];
}

console.log("Highest marks:", highest);
console.log("Lowest marks:", lowest);
console.log("Total marks:", total);

let average = total / marks.length;

console.log("Average marks:", average);


console.log("Students who scored above 75:");

for (let i = 0; i < marks.length; i++) 
{

    if (marks[i] > 75) 
    {
        console.log(marks[i]);
    }
}

console.log("Students who passed:");

for (let i = 0; i < marks.length; i++) 
{

    if (marks[i] >= 50) 
    {
        console.log(marks[i]);
    }
}