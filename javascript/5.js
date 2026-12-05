let movies = ["Avatar", "Titanic", "Inception", "Interstellar", "Avengers"];

console.log("Movies:", movies);

movies.push("Joker");

console.log("After adding a movie:", movies);

movies.splice(2, 1);

console.log("After removing a movie:", movies);

let searchMovie = "Titanic";

if (movies.includes(searchMovie))
{
    console.log("Movie found:", searchMovie);
}
else
{
    console.log("Movie not found:", searchMovie);
}

movies.sort();

console.log("Sorted movies:", movies);

console.log("All movies:");

movies.forEach(function(movie)
{
    console.log(movie);
});