const nodemailer =
require("nodemailer");
let transporter =
nodemailer.createTransport({
service:"gmail",
auth:{user:"piyushscript@gmail.com",
pass:"uptc wnpg zdnm oxhw"
}
});
let mailOptions={
from:"piyushscript@gmail.com",
to:"vyankateshrohokale@gmail.com",
subject:"Node.js Email Test",
text:"Email sent using Node.js"
};

transporter.sendMail(
mailOptions,
function(error,info){
if(error)
console.log(error);
else
console.log(
"Email sent successfully"
);
});