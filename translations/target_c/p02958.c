#include<stdio.h>
int main()
{
    int a,i,j=0;

    scanf("%d",&a);

    int A[a];

    for(i=0;i<a;i++)
    {
        scanf("%d",&A[i]);

        if(A[i]!=i+1) j++;
    }

    if(j>2) printf("NO\n");
    else printf("YES\n");

    return 0;
}
