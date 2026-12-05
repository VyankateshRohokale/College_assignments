let student = {
    id: 101,
    name: "Rahul",
    age: 20,
    course: "JavaScript",
    marks: 85
};

console.log("Student details:", student);

student.marks = 90;

student.course = "Web Development";

student.city = "Mumbai";

delete student.age;

console.log("Updated student:", student);

console.log("Keys:");

Object.keys(student).forEach(function(key)
{
    console.log(key);
});

console.log("Values:");

Object.values(student).forEach(function(value)
{
    console.log(value);
});