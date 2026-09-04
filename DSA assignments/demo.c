#include <stdio.h>
#include <stdlib.h>





struct Node
{
    int data;
    struct Node *next;};


struct Node *front = NULL;

struct Node *rear = NULL;

void enqueue()
{
    struct Node *newNode;
        newNode = (struct Node *)malloc(sizeof(struct Node));
        printf("Enter the value to be inserted : ");
        scanf("%d", &newNode->data);

    if(front == NULL )
    {
        printf("Queue is empty , newnode is front node now.....\n");
        front = newNode;
        newNode->next = NULL;
        rear = newNode;

    }
    else
    {
        

        

        newNode->next = NULL;

        rear->next = newNode;
        rear = newNode;

        printf("%d is inserted in the queue\n", newNode->data);
    }

}






void dequeue()
{
    if(front == NULL)
    {
        printf("The queue is empty....");
        return;
    }
    else
    {
         struct Node *temp = front;
         front = front->next;
         if(front == NULL)
         {
            rear = NULL;
         }
         free(temp);
    }
    return;
}

void peek()
{
    if(front == NULL)
    {
         printf("queue is empty.....");
    }
    else
    {
        printf("peek element : %d",front->data);
    }
    return;
}

void isEmpty()
{
    if(front == NULL)
    {
        printf("The queue is Empty...");
    }
    else
    {
        printf("Queue is not empty");
    }

    return;
}

void size()
{
    if(front == NULL)
    {
        printf("The queue ios empty");
        return;
    }
    int count =1;
    struct Node *temp;
    temp = (struct Node *)malloc(sizeof(struct Node));
    temp = front;
    while(temp->next != NULL)
    {
        count++;
        temp = temp->next;
    }
    printf("Size of queue is : %d",count);
    return;

}



int main()
{
 
    struct Node *newNode;
    struct Node *temp;

    int n;
    int i;
    int value;

    printf("Enter number of elements: ");
    scanf("%d", &n);

    int arr[n];

    printf("\nEnter %d elements: ", n);

    for(i = 0; i < n; i++)
    {
        scanf("%d", &arr[i]);
    }

    for(i = 0; i < n; i++)
    {
        

        newNode = (struct Node *)malloc(sizeof(struct Node));

        newNode->data = arr[i];
        newNode->next = NULL;

        if(front == NULL)
        {
            front = newNode;
            rear = newNode;
        }
        else
        {
            rear->next = newNode;
            rear = newNode;
        }
    }

    printf("\nCurrent Queue: ");

    temp = front;

    while(temp != NULL)
    {
        printf("%d -> ", temp->data);
        temp = temp->next;
    }

    printf("NULL\n");



    int operation = 0;
    printf("Enter the operation you want to perform : \n0 : exit \n  1: Enqueue \n2 : dequeue \n3 : peek \n4 : isEmpty \n5 : size\n");

        scanf("%d",&operation);

        if(operation == 0)
        {
            return 0;
        }
else if(operation == 1)
{
    enqueue();
}
else if(operation == 2)
{
    dequeue();
}
else if(operation == 3)
{
    peek();
}
else if(operation == 4)
{
    isEmpty();
}
else if(operation == 5)
{
    size();
}

printf("\nfinal queue: \n");

    temp = front;
    while(temp != NULL)
    {
        printf("%d -> ", temp->data);
        temp = temp->next;
    }

    printf("NULL\n");



    return 0;
}